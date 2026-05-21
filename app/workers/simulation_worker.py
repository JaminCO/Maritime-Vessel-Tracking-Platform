"""
Live Vessel Traffic Simulator Background Worker
──────────────────────────────────────────────
Background service that generates mock vessel movements inside the active
bounding box configuration. Writes updates to Redis and broadcasts to
WebSocket clients in real-time.

Run standalone:  python -m app.workers.simulation_worker
"""

import asyncio
import logging
import math
import random
from datetime import datetime, timezone
from typing import Optional, List, Dict

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.redis import get_redis
from app.db.session import AsyncSessionLocal
from app.core.coastline import is_water, random_water_point, steer_away_from_land
from app.services.vessel_service import get_or_create_vessel_from_ais, save_position
from app.services.websocket_manager import manager as ws_manager

logger = logging.getLogger(__name__)

MOCK_VESSELS = [
    {"name": "OCEAN VANGUARD", "type": "Cargo", "flag": "Nigeria"},
    {"name": "LAGOS NAVIGATOR", "type": "Tanker", "flag": "Nigeria"},
    {"name": "NIGER STAR", "type": "Tug", "flag": "Nigeria"},
    {"name": "GULF CONQUEROR", "type": "High Speed Craft", "flag": "Nigeria"},
    {"name": "BONNY EXPRESS", "type": "Passenger", "flag": "Nigeria"},
    {"name": "CALABAR PRINCE", "type": "Cargo", "flag": "Nigeria"},
    {"name": "ESCRAVOS LEADER", "type": "Supply Vessel", "flag": "Nigeria"},
    {"name": "ATLANTIC SEAFARER", "type": "Sailing", "flag": "Nigeria"},
    {"name": "DELTA QUEEN", "type": "Pleasure Craft", "flag": "Nigeria"},
    {"name": "WARRI PIONEER", "type": "Tanker", "flag": "Nigeria"},
    {"name": "PORT HARCOURT I", "type": "Cargo", "flag": "Nigeria"},
    {"name": "IBOM MAJESTY", "type": "Tanker", "flag": "Nigeria"},
    {"name": "FORCADOS SPIRIT", "type": "Other", "flag": "Nigeria"},
    {"name": "EKO DOCKER", "type": "Tug", "flag": "Nigeria"},
    {"name": "GULF OF GUINEA EXPRESS", "type": "Cargo", "flag": "Nigeria"},
]

# Queue for batch writing positions to PostgreSQL
_position_queue: asyncio.Queue = asyncio.Queue(maxsize=10_000)


class TrafficSimulator:
    def __init__(self):
        self._running = False
        self.vessels_state: List[Dict] = []
        
        # Bounding box coordinates: [[min_lat, min_lon], [max_lat, max_lon]]
        coords = settings.ais_bounding_box_coords
        self.min_lat = coords[0][0]
        self.min_lon = coords[0][1]
        self.max_lat = coords[1][0]
        self.max_lon = coords[1][1]

    async def start(self) -> None:
        self._running = True
        logger.info(
            "Starting Vessel Traffic Simulator inside bounds: Lat [%s, %s], Lon [%s, %s]",
            self.min_lat, self.max_lat, self.min_lon, self.max_lon
        )

        # 1. Pre-seed database if history logging is enabled
        if settings.SAVE_POSITION_HISTORY:
            try:
                async with AsyncSessionLocal() as db:
                    for i, mock in enumerate(MOCK_VESSELS):
                        mmsi = f"999201{i:03d}"
                        await get_or_create_vessel_from_ais(
                            db=db,
                            mmsi=mmsi,
                            ais_data={
                                "name": mock["name"],
                                "imo": f"90082{i:02d}",
                                "callsign": f"5N{i:02d}M",
                                "vessel_type": mock["type"],
                                "flag": mock["flag"]
                            }
                        )
                logger.info("Mock vessels successfully pre-seeded in PostgreSQL.")
            except Exception as e:
                logger.error("Failed to pre-seed mock vessels in database: %s", e)

        # 2. Setup Redis state and generate initial vessel parameters
        redis = await get_redis()
        self.vessels_state = []

        for i, mock in enumerate(MOCK_VESSELS):
            mmsi = f"999201{i:03d}"

            # Pre-seed static data in Redis cache
            static_key = f"vessel:{mmsi}:static"
            await redis.hset(static_key, mapping={
                "name": mock["name"],
                "imo": f"90082{i:02d}",
                "callsign": f"5N{i:02d}M",
                "ship_type": mock["type"],
                "flag": mock["flag"]
            })
            await redis.expire(static_key, settings.STATIC_CACHE_TTL)

            # Pre-seed voyage details in Redis cache
            voyage_key = f"vessel:{mmsi}:voyage"
            await redis.hset(voyage_key, mapping={
                "destination": random.choice(["Lagos Port", "Bonny Island", "Calabar Port", "Onne Port", "Offshore Terminal"]),
                "draught": f"{random.uniform(5.0, 15.0):.1f}",
                "eta": datetime.now(timezone.utc).strftime("%d-%m %H:%M")
            })
            await redis.expire(voyage_key, settings.STATIC_CACHE_TTL)

            # Distribute ships in WATER areas inside active bounding box
            lat, lon = random_water_point(self.min_lat, self.max_lat, self.min_lon, self.max_lon)
            heading = random.randint(0, 359)
            speed = random.uniform(8.0, 18.0)  # Knots

            self.vessels_state.append({
                "mmsi": mmsi,
                "name": mock["name"],
                "type": mock["type"],
                "lat": lat,
                "lon": lon,
                "heading": heading,
                "speed": speed
            })

        # 3. Spin up loop tasks
        await asyncio.gather(
            self._simulation_loop(),
            self._db_writer_loop()
        )

    async def stop(self) -> None:
        self._running = False

    async def _simulation_loop(self) -> None:
        dt = 3  # Simulation tick interval in seconds
        redis = await get_redis()

        # Clear density cache initially to refresh visualization grid
        keys = await redis.keys("traffic:density:*")
        if keys:
            await redis.delete(*keys)

        logger.info("Vessel simulator physics loop started")
        while self._running:
            try:
                timestamp_str = datetime.now(timezone.utc).isoformat()

                for state in self.vessels_state:
                    lat = state["lat"]
                    lon = state["lon"]
                    heading = state["heading"]
                    speed = state["speed"]
                    mmsi = state["mmsi"]

                    # Speed in m/s (1 knot = 0.51444 m/s)
                    speed_mps = speed * 0.51444
                    dist = speed_mps * dt

                    heading_rad = math.radians(heading)
                    lat_rad = math.radians(lat)

                    # Earth radius in meters
                    R = 6378137.0

                    # Calculate deltas using spherical Earth approximation (dead reckoning)
                    dlat = (dist * math.cos(heading_rad)) / R * (180.0 / math.pi)
                    dlon = (dist * math.sin(heading_rad)) / (R * math.cos(lat_rad)) * (180.0 / math.pi)

                    new_lat = lat + dlat
                    new_lon = lon + dlon

                    # Boundary collision checking — steer back toward center if out of bounds
                    out_of_bounds = False
                    if new_lat < self.min_lat or new_lat > self.max_lat:
                        out_of_bounds = True
                    if new_lon < self.min_lon or new_lon > self.max_lon:
                        out_of_bounds = True

                    if out_of_bounds:
                        center_lat = (self.min_lat + self.max_lat) / 2.0
                        center_lon = (self.min_lon + self.max_lon) / 2.0
                        dy = center_lat - lat
                        dx = (center_lon - lon) * math.cos(lat_rad)
                        target_heading = math.degrees(math.atan2(dx, dy))
                        
                        # Set heading toward center with noise
                        heading = int((target_heading + random.uniform(-15, 15) + 360) % 360)
                        
                        # Reset slightly inside borders to avoid oscillation
                        new_lat = max(min(new_lat, self.max_lat - 0.02), self.min_lat + 0.02)
                        new_lon = max(min(new_lon, self.max_lon - 0.02), self.min_lon + 0.02)
                    else:
                        # Introduce minor cruising route variance
                        if random.random() < 0.07:  # 7% chance to steer slightly
                            heading = int((heading + random.choice([-20, -10, 10, 20]) + 360) % 360)
                        if random.random() < 0.05:  # 5% chance to speed up or slow down
                            speed = max(4.0, min(22.0, speed + random.choice([-1.5, -0.5, 0.5, 1.5])))

                    # Land collision checking — prevent ships from sailing onto land
                    if not is_water(new_lat, new_lon):
                        new_lat = lat   # revert to previous (water) position
                        new_lon = lon
                        heading = steer_away_from_land(lat, lon, heading)

                    # Save updated position states
                    state["lat"] = new_lat
                    state["lon"] = new_lon
                    state["heading"] = heading
                    state["speed"] = speed

                    # Write position telemetry to Redis cache
                    pos_key = f"vessel:{mmsi}:position"
                    await redis.hset(pos_key, mapping={
                        "lat": f"{new_lat:.5f}",
                        "lon": f"{new_lon:.5f}",
                        "heading": str(heading),
                        "speed": f"{speed:.1f}",
                        "nav_status": "0",  # Underway using engine
                        "timestamp": timestamp_str
                    })
                    await redis.expire(pos_key, settings.POSITION_CACHE_TTL)
                    
                    # Update active vessels collection
                    await redis.sadd("active:vessels", mmsi)

                    # Broadcast telemetry through Websockets to all client map listeners
                    await ws_manager.broadcast("position_update", {
                        "mmsi": mmsi,
                        "lat": round(new_lat, 5),
                        "lon": round(new_lon, 5),
                        "heading": heading,
                        "speed": round(speed, 1),
                        "timestamp": timestamp_str
                    })

                    # Enqueue for database logs if enabled
                    if settings.SAVE_POSITION_HISTORY:
                        try:
                            _position_queue.put_nowait({
                                "mmsi": mmsi,
                                "lat": new_lat,
                                "lon": new_lon,
                                "heading": heading,
                                "speed": speed,
                                "nav_status": "0",
                                "timestamp": timestamp_str
                            })
                        except asyncio.QueueFull:
                            pass

            except Exception as e:
                logger.error("Error in simulator physics tick: %s", e)

            await asyncio.sleep(dt)

    async def _db_writer_loop(self) -> None:
        """Drains position queue and performs batch writes to PostgreSQL database."""
        if not settings.SAVE_POSITION_HISTORY:
            logger.info("Simulator DB writer loop disabled (SAVE_POSITION_HISTORY is false)")
            return

        logger.info("Simulator DB writer loop active")
        batch: list = []
        BATCH_SIZE = 50
        FLUSH_INTERVAL = 10

        while self._running:
            try:
                deadline = asyncio.get_event_loop().time() + FLUSH_INTERVAL
                while len(batch) < BATCH_SIZE:
                    remaining = deadline - asyncio.get_event_loop().time()
                    if remaining <= 0:
                        break
                    try:
                        item = await asyncio.wait_for(_position_queue.get(), timeout=remaining)
                        batch.append(item)
                    except asyncio.TimeoutError:
                        break

                if batch:
                    await self._flush_positions(batch)
                    batch = []

            except Exception as exc:
                logger.exception("Simulator DB writer error: %s", exc)
                await asyncio.sleep(5)

    async def _flush_positions(self, batch: list) -> None:
        async with AsyncSessionLocal() as db:
            for item in batch:
                try:
                    ts = datetime.fromisoformat(item["timestamp"])
                except (ValueError, AttributeError):
                    ts = datetime.now(timezone.utc)
                try:
                    await save_position(
                        db=db,
                        mmsi=item["mmsi"],
                        lat=item["lat"],
                        lon=item["lon"],
                        heading=item.get("heading"),
                        speed=item.get("speed"),
                        nav_status=item.get("nav_status"),
                        timestamp=ts,
                    )
                except Exception:
                    pass


async def _run_standalone():
    from app.db.redis import init_redis
    import sys
    
    # Configure logs for debugging standalone simulation run
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s — %(message)s")
    await init_redis()
    
    simulator = TrafficSimulator()
    try:
        await simulator.start()
    except KeyboardInterrupt:
        await simulator.stop()


if __name__ == "__main__":
    asyncio.run(_run_standalone())
