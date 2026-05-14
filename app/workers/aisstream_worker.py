"""
AISStream Connector Worker
──────────────────────────
Singleton background service that maintains a persistent WebSocket connection
to AISStream. Responsible for:
  - Receiving live AIS messages
  - Writing positions to Redis (with TTL)
  - Maintaining the active:vessels set
  - Broadcasting position_update events to frontend WS clients
  - Batch-queuing positions for PostgreSQL storage

Run standalone:  python -m app.workers.aisstream_worker
Or started automatically by the FastAPI lifespan handler.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Optional

import websockets
from websockets.exceptions import ConnectionClosedError, ConnectionClosedOK
import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.redis import get_redis
from app.db.session import AsyncSessionLocal
from app.services.vessel_service import save_position
from app.services.websocket_manager import manager as ws_manager

logger = logging.getLogger(__name__)

# In-memory queue for async position batch inserts to Postgres
_position_queue: asyncio.Queue = asyncio.Queue(maxsize=10_000)


class AISStreamConnector:
    def __init__(self):
        self.url = settings.AISSTREAM_URL
        self.api_key = settings.AISSTREAM_API_KEY
        self.bounding_boxes = [settings.ais_bounding_box_coords]
        self._running = False
        self._reconnect_delay = 5       # seconds, grows on repeated failures
        self._max_reconnect_delay = 120

    # ── Public lifecycle ──────────────────────────────────────────────────────

    async def start(self) -> None:
        """Entry point — starts both the stream loop and the DB writer loop."""
        self._running = True
        await asyncio.gather(
            self._stream_loop(),
            self._db_writer_loop(),
        )

    async def stop(self) -> None:
        self._running = False

    # ── Internal loops ────────────────────────────────────────────────────────

    async def _stream_loop(self) -> None:
        """Outer retry loop — reconnects automatically on any failure."""
        while self._running:
            try:
                await self._connect_and_stream()
                self._reconnect_delay = 5   # Reset on clean disconnect
            except ConnectionClosedOK as exc:
                logger.warning("AISStream websocket closed cleanly: %s — reconnecting in %ds", exc, self._reconnect_delay)
                await asyncio.sleep(self._reconnect_delay)
            except ConnectionClosedError as exc:
                logger.warning(
                    "AISStream websocket closed unexpectedly: code=%s reason=%s exc=%s — reconnecting in %ds",
                    exc.code,
                    exc.reason,
                    exc,
                    self._reconnect_delay,
                )
                await asyncio.sleep(self._reconnect_delay)
            except Exception as exc:
                logger.error("AISStream connection error: %s — retrying in %ds", exc, self._reconnect_delay)
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)

    async def _connect_and_stream(self) -> None:
        logger.info("Connecting to AISStream at %s", self.url)
        async with websockets.connect(
            self.url,
            ping_interval=20,
            ping_timeout=30,
            close_timeout=10,
        ) as ws:
            # Subscribe
            subscription = {
                "Apikey": self.api_key,
                "BoundingBoxes": self.bounding_boxes,
                # Use numeric AISStream message type codes, not the string names.
                "FilterMessageTypes": [1, 2, 3, 5, 8],
            }
            subscription_debug = {**subscription, "Apikey": "<redacted>"}
            logger.debug("AISStream subscription payload: %s", subscription_debug)
            await ws.send(json.dumps(subscription))
            logger.info("AISStream subscription sent. Streaming…")

            async for raw in ws:
                if not self._running:
                    break
                try:
                    message = json.loads(raw)
                    await self._handle_message(message)
                except json.JSONDecodeError:
                    logger.warning("Non-JSON message from AISStream: %s", raw[:120])
                except Exception as exc:
                    # Check if it's an error message from AISStream
                    if isinstance(raw, (str, bytes)):
                        try:
                            error_payload = json.loads(raw)
                            if "error" in error_payload:
                                logger.error("AISStream server error: %s", error_payload["error"])
                        except:
                            pass
                    logger.exception("Error processing AIS message: %s", exc)

    async def _handle_message(self, message: dict) -> None:
        msg_type = message.get("MessageType", "")
        meta = message.get("MetaData", {})
        mmsi = str(meta.get("MMSI", "")).zfill(9)

        if not mmsi or mmsi == "000000000":
            return

        redis = await get_redis()

        if msg_type == "PositionReport":
            await self._handle_position(redis, mmsi, message, meta)

        elif msg_type == "ShipStaticData":
            await self._handle_static(redis, mmsi, message)

        elif msg_type == "VoyageData":
            await self._handle_voyage(redis, mmsi, message)

    async def _handle_position(
        self, redis: aioredis.Redis, mmsi: str, message: dict, meta: dict
    ) -> None:
        msg = message.get("Message", {}).get("PositionReport", {})
        lat = msg.get("Latitude")
        lon = msg.get("Longitude")

        if lat is None or lon is None:
            return

        heading = msg.get("TrueHeading")
        speed = msg.get("SpeedOverGround")
        nav_status = msg.get("NavigationalStatus")
        timestamp_str = meta.get("time_utc") or meta.get("Time") or datetime.now(timezone.utc).isoformat()

        # 1. Update Redis position cache
        position_data = {
            "lat": str(lat),
            "lon": str(lon),
            "heading": str(heading) if heading is not None else "",
            "speed": str(speed) if speed is not None else "",
            "nav_status": str(nav_status) if nav_status is not None else "",
            "timestamp": timestamp_str,
        }
        await redis.hset(f"vessel:{mmsi}:position", mapping=position_data)
        await redis.expire(f"vessel:{mmsi}:position", settings.POSITION_CACHE_TTL)

        # 2. Keep active:vessels set current
        await redis.sadd("active:vessels", mmsi)
        # We use position TTL as proxy; a separate cleanup job can remove stale MMSIs
        # For now we rely on get_all_active_positions filtering out empty hashes

        # 3. Broadcast to all connected WebSocket clients
        await ws_manager.broadcast("position_update", {
            "mmsi": mmsi,
            "lat": lat,
            "lon": lon,
            "heading": heading,
            "speed": speed,
            "timestamp": timestamp_str,
        })

        # 4. Enqueue for PostgreSQL batch insert (non-blocking)
        try:
            _position_queue.put_nowait({
                "mmsi": mmsi,
                "lat": lat,
                "lon": lon,
                "heading": heading,
                "speed": speed,
                "nav_status": str(nav_status) if nav_status is not None else None,
                "timestamp": timestamp_str,
            })
        except asyncio.QueueFull:
            logger.warning("Position queue full — dropping position for MMSI %s", mmsi)

    async def _handle_static(self, redis: aioredis.Redis, mmsi: str, message: dict) -> None:
        msg = message.get("Message", {}).get("ShipStaticData", {})
        name = msg.get("Name", "").strip()
        imo = str(msg.get("ImoNumber", ""))
        callsign = msg.get("CallSign", "").strip()
        ship_type = str(msg.get("Type", ""))

        static_data = {k: v for k, v in {
            "name": name,
            "imo": imo,
            "callsign": callsign,
            "ship_type": ship_type,
        }.items() if v}

        if static_data:
            await redis.hset(f"vessel:{mmsi}:static", mapping=static_data)
            await redis.expire(f"vessel:{mmsi}:static", settings.STATIC_CACHE_TTL)

    async def _handle_voyage(self, redis: aioredis.Redis, mmsi: str, message: dict) -> None:
        msg = message.get("Message", {}).get("VoyageData", {})
        destination = msg.get("Destination", "").strip()
        draught = msg.get("Draught")
        eta = msg.get("Eta", "")

        voyage_data = {k: v for k, v in {
            "destination": destination,
            "draught": str(draught) if draught else "",
            "eta": str(eta),
        }.items() if v}

        if voyage_data:
            await redis.hset(f"vessel:{mmsi}:voyage", mapping=voyage_data)
            await redis.expire(f"vessel:{mmsi}:voyage", settings.STATIC_CACHE_TTL)

    # ── DB writer loop ────────────────────────────────────────────────────────

    async def _db_writer_loop(self) -> None:
        """
        Drains _position_queue in batches and writes to PostgreSQL.
        Runs as a separate coroutine to avoid blocking the AIS stream.
        Only stores positions for verified vessels (those in the vessels table).
        """
        logger.info("DB writer loop started")
        batch: list = []
        BATCH_SIZE = 50
        FLUSH_INTERVAL = 10  # seconds

        while self._running:
            try:
                # Collect up to BATCH_SIZE items within FLUSH_INTERVAL seconds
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
                logger.exception("DB writer error: %s", exc)
                await asyncio.sleep(5)

    async def _flush_positions(self, batch: list) -> None:
        async with AsyncSessionLocal() as db:
            for item in batch:
                try:
                    ts = datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00"))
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
                    # Silently skip positions for unverified vessels (FK constraint)
                    pass


# ── Standalone entry point ───────────────────────────────────────────────────

async def _run_standalone():
    from app.db.redis import init_redis
    logging.basicConfig(level=logging.INFO)
    await init_redis()
    connector = AISStreamConnector()
    try:
        await connector.start()
    except KeyboardInterrupt:
        await connector.stop()


if __name__ == "__main__":
    asyncio.run(_run_standalone())
