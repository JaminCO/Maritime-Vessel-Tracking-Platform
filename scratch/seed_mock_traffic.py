"""
Seed Mock Vessel Traffic Data in Redis.
This script populates Redis with mock vessel position and static data
specifically within the Gulf of Guinea (Nigerian Waters) bounding box.
This allows visual and API testing of the Map and Traffic endpoints.

Run with:
  python scratch/seed_mock_traffic.py
"""
import asyncio
import random
import time
import os
import sys
from datetime import datetime, timezone

# Add parent directory to path to allow importing app module
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import redis.asyncio as aioredis
from app.core.config import settings

# Bounding box coordinates for Nigeria/Gulf of Guinea (min_lon, min_lat, max_lon, max_lat)
# Under Settings: settings.AIS_BOUNDING_BOX default is "4.0,7.0,10.0,15.0"
# However, Nigeria coast is roughly: lat: 3.5 to 7.0, lon: 2.0 to 9.0
MIN_LON, MIN_LAT, MAX_LON, MAX_LAT = 2.0, 3.5, 9.0, 7.0

MOCK_VESSELS = [
    {"name": "OCEAN VANGUARD", "type": "Cargo"},
    {"name": "LAGOS NAVIGATOR", "type": "Tanker"},
    {"name": "NIGER STAR", "type": "Tug"},
    {"name": "GULF CONQUEROR", "type": "High Speed Craft"},
    {"name": "BONNY EXPRESS", "type": "Passenger"},
    {"name": "CALABAR PRINCE", "type": "Cargo"},
    {"name": "ESCRAVOS LEADER", "type": "Supply Vessel"},
    {"name": "ATLANTIC SEAFARER", "type": "Sailing"},
    {"name": "DELTA QUEEN", "type": "Pleasure Craft"},
    {"name": "WARRI PIONEER", "type": "Tanker"},
    {"name": "PORT HARCOURT I", "type": "Cargo"},
    {"name": "IBOM MAJESTY", "type": "Tanker"},
    {"name": "FORCADOS SPIRIT", "type": "Other"},
    {"name": "EKO DOCKER", "type": "Tug"},
    {"name": "GULF OF GUINEA EXPRESS", "type": "Cargo"},
]


async def seed_data():
    print(f"Connecting to Redis at: {settings.REDIS_URL}")
    r = await aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    try:
        # Clear existing keys to have a fresh state
        print("Cleaning active:vessels and mock cached vessel keys...")
        active_mmsis = await r.smembers("active:vessels")
        for mmsi in active_mmsis:
            await r.delete(f"vessel:{mmsi}:position")
            await r.delete(f"vessel:{mmsi}:static")
            await r.delete(f"vessel:{mmsi}:voyage")
        await r.delete("active:vessels")

        print(f"Generating {len(MOCK_VESSELS)} mock vessels in Nigerian waters...")
        
        for i, mock in enumerate(MOCK_VESSELS):
            mmsi = f"999201{i:03d}"  # 9-digit mock MMSI
            
            # Generate random coordinate within bounds
            lat = round(random.uniform(MIN_LAT, MAX_LAT), 5)
            lon = round(random.uniform(MIN_LON, MAX_LON), 5)
            heading = random.randint(0, 359)
            speed = round(random.uniform(0.0, 22.0), 1)
            timestamp = datetime.now(timezone.utc).isoformat()
            
            # 1. Save Position Hash
            pos_key = f"vessel:{mmsi}:position"
            await r.hset(pos_key, mapping={
                "lat": str(lat),
                "lon": str(lon),
                "heading": str(heading),
                "speed": str(speed),
                "nav_status": str(random.choice([0, 1, 5, 8])), # Underway, Anchored, Moored, Underway Sailing
                "timestamp": timestamp
            })
            await r.expire(pos_key, 7200) # 2 hours TTL for testing
            
            # 2. Save Static Hash
            static_key = f"vessel:{mmsi}:static"
            await r.hset(static_key, mapping={
                "name": mock["name"],
                "imo": f"90082{i:02d}",
                "callsign": f"5N{i:02d}M",
                "ship_type": mock["type"],
                "flag": "Nigeria"
            })
            await r.expire(static_key, 7200)

            # 3. Add to active set
            await r.sadd("active:vessels", mmsi)
            print(f"  [+] Seeded {mock['name']} (MMSI: {mmsi}) at Lat: {lat}, Lon: {lon}")

        # Clear any cached density results to force recalculation
        keys = await r.keys("traffic:density:*")
        if keys:
            await r.delete(*keys)
            print("Cleared traffic density cache.")

        total_active = await r.scard("active:vessels")
        print(f"\nSuccess! Successfully seeded {total_active} vessels in Redis.")
        print("You are ready to test the Map & Traffic API endpoints!")

    except Exception as e:
        print(f"Error seeding data: {e}", file=sys.stderr)
    finally:
        await r.aclose()


if __name__ == "__main__":
    asyncio.run(seed_data())
