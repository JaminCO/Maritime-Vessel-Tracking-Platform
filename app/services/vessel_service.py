from datetime import datetime, timedelta, timezone
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import redis.asyncio as aioredis

from app.models.vessel import Vessel
from app.models.position import PositionHistory
from app.schemas.schemas import PositionData


async def get_vessel_by_mmsi(db: AsyncSession, mmsi: str) -> Optional[Vessel]:
    result = await db.execute(select(Vessel).where(Vessel.mmsi == mmsi))
    return result.scalar_one_or_none()


async def get_or_create_vessel_from_ais(
    db: AsyncSession,
    mmsi: str,
    ais_data: dict,
    verified_by: Optional[str] = None,
) -> Vessel:
    vessel = await get_vessel_by_mmsi(db, mmsi)
    if vessel:
        # Update static fields
        vessel.name = ais_data.get("name", vessel.name)
        vessel.imo = ais_data.get("imo", vessel.imo)
        vessel.vessel_type = ais_data.get("vessel_type", vessel.vessel_type)
        vessel.flag_state = ais_data.get("flag", vessel.flag_state)
        vessel.callsign = ais_data.get("callsign", vessel.callsign)
    else:
        vessel = Vessel(
            mmsi=mmsi,
            name=ais_data.get("name", "Unknown"),
            imo=ais_data.get("imo"),
            vessel_type=ais_data.get("vessel_type"),
            flag_state=ais_data.get("flag"),
            callsign=ais_data.get("callsign"),
            verification_status="verified",
            verified_at=datetime.now(timezone.utc),
            verified_by=verified_by,
        )
        db.add(vessel)
    await db.commit()
    await db.refresh(vessel)
    return vessel


async def get_position_from_redis(redis: aioredis.Redis, mmsi: str) -> Optional[PositionData]:
    data = await redis.hgetall(f"vessel:{mmsi}:position")
    if not data:
        return None
    return PositionData(
        lat=float(data["lat"]) if "lat" in data else None,
        lon=float(data["lon"]) if "lon" in data else None,
        heading=int(data["heading"]) if "heading" in data else None,
        speed=float(data["speed"]) if "speed" in data else None,
        timestamp=data.get("timestamp"),
    )


async def get_position_history(
    db: AsyncSession,
    mmsi: str,
    days: int = 7,
) -> List[PositionHistory]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    result = await db.execute(
        select(PositionHistory)
        .where(PositionHistory.mmsi == mmsi)
        .where(PositionHistory.timestamp >= since)
        .order_by(PositionHistory.timestamp.desc())
        .limit(1000)
    )
    return result.scalars().all()


async def save_position(
    db: AsyncSession,
    mmsi: str,
    lat: float,
    lon: float,
    heading: Optional[int],
    speed: Optional[float],
    nav_status: Optional[str],
    timestamp: datetime,
) -> None:
    record = PositionHistory(
        mmsi=mmsi,
        latitude=lat,
        longitude=lon,
        heading=heading,
        speed_over_ground=speed,
        navigational_status=nav_status,
        timestamp=timestamp,
    )
    db.add(record)
    await db.commit()
