import hashlib
import json
import math
from typing import List, Optional
import redis.asyncio as aioredis

from app.core.config import settings
from app.schemas.schemas import DensityResponse, OtherVesselResponse


def _bounds_hash(min_lat: float, min_lon: float, max_lat: float, max_lon: float) -> str:
    key = f"{min_lat:.4f},{min_lon:.4f},{max_lat:.4f},{max_lon:.4f}"
    return hashlib.md5(key.encode()).hexdigest()[:16]


def _in_bounds(lat: float, lon: float, min_lat: float, min_lon: float, max_lat: float, max_lon: float) -> bool:
    return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon


async def get_all_active_positions(redis: aioredis.Redis) -> List[dict]:
    """Fetch all MMSIs from the active:vessels set and their cached positions."""
    mmsi_set = await redis.smembers("active:vessels")
    positions = []
    for mmsi in mmsi_set:
        data = await redis.hgetall(f"vessel:{mmsi}:position")
        if data and "lat" in data and "lon" in data:
            try:
                positions.append({
                    "mmsi": mmsi,
                    "lat": float(data["lat"]),
                    "lon": float(data["lon"]),
                    "heading": int(data["heading"]) if data.get("heading") else None,
                    "speed": float(data["speed"]) if data.get("speed") else None,
                    "timestamp": data.get("timestamp"),
                })
            except (ValueError, KeyError):
                continue
    return positions


async def get_density(
    redis: aioredis.Redis,
    min_lat: float,
    min_lon: float,
    max_lat: float,
    max_lon: float,
    grid_size: int = 10,
) -> DensityResponse:
    cache_key = f"traffic:density:{_bounds_hash(min_lat, min_lon, max_lat, max_lon)}"
    cached = await redis.get(cache_key)
    if cached:
        data = json.loads(cached)
        data["cached"] = True
        return DensityResponse(**data)

    all_positions = await get_all_active_positions(redis)

    # Filter to requested bounds
    in_bounds = [
        p for p in all_positions
        if _in_bounds(p["lat"], p["lon"], min_lat, min_lon, max_lat, max_lon)
    ]

    # Build grid
    lat_step = (max_lat - min_lat) / grid_size
    lon_step = (max_lon - min_lon) / grid_size
    grid: dict[tuple, int] = {}

    for p in in_bounds:
        col = min(int((p["lon"] - min_lon) / lon_step), grid_size - 1)
        row = min(int((p["lat"] - min_lat) / lat_step), grid_size - 1)
        grid[(row, col)] = grid.get((row, col), 0) + 1

    grid_list = [
        {
            "lat": round(min_lat + (r + 0.5) * lat_step, 4),
            "lon": round(min_lon + (c + 0.5) * lon_step, 4),
            "count": cnt,
        }
        for (r, c), cnt in grid.items()
        if cnt > 0
    ]

    result = {
        "vessel_count": len(in_bounds),
        "grid": grid_list,
        "bounds": {"min_lat": min_lat, "min_lon": min_lon, "max_lat": max_lat, "max_lon": max_lon},
        "cached": False,
    }

    # Cache for TTL
    await redis.setex(cache_key, settings.DENSITY_CACHE_TTL, json.dumps(result))
    return DensityResponse(**result)


async def get_other_vessels(
    redis: aioredis.Redis,
    min_lat: float,
    min_lon: float,
    max_lat: float,
    max_lon: float,
    fleet_mmsis: Optional[List[str]] = None,
) -> List[OtherVesselResponse]:
    """Return vessels in bounds that are NOT in the user's fleet."""
    fleet_set = set(fleet_mmsis or [])
    all_positions = await get_all_active_positions(redis)

    results = []
    for p in all_positions:
        if p["mmsi"] in fleet_set:
            continue
        if not _in_bounds(p["lat"], p["lon"], min_lat, min_lon, max_lat, max_lon):
            continue
        name = await redis.hget(f"vessel:{p['mmsi']}:static", "name")
        results.append(OtherVesselResponse(
            mmsi=p["mmsi"],
            lat=p["lat"],
            lon=p["lon"],
            heading=p.get("heading"),
            speed=p.get("speed"),
            name=name,
        ))
    return results


async def get_active_vessel_count(redis: aioredis.Redis) -> int:
    return await redis.scard("active:vessels")
