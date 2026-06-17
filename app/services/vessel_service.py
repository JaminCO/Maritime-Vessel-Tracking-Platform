from datetime import datetime, timedelta, timezone
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import redis.asyncio as aioredis

from app.models.vessel import Vessel
from app.models.position import PositionHistory
from app.schemas.schemas import PositionData, VesselCreateRequest, VesselResponse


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
            verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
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
        lat=float(data["lat"]) if data.get("lat") else None,
        lon=float(data["lon"]) if data.get("lon") else None,
        heading=int(float(data["heading"])) if data.get("heading") else None,
        speed=float(data["speed"]) if data.get("speed") else None,
        timestamp=data.get("timestamp"),
    )


async def get_position_history(
    db: AsyncSession,
    mmsi: str,
    days: int = 7,
) -> List[PositionHistory]:
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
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
        timestamp=timestamp.replace(tzinfo=None) if timestamp.tzinfo else timestamp,
    )
    db.add(record)
    await db.commit()

async def create_vessel(db: AsyncSession, payload: VesselCreateRequest) -> VesselResponse:
    """Create a new vessel from the provided request payload.
    Returns a VesselResponse Pydantic model.
    """
    vessel = Vessel(
        mmsi=payload.mmsi,
        imo=payload.imo,
        name=payload.name,
        vessel_type=payload.vessel_type,
        length_loa=payload.length_loa,
        breadth=payload.breadth,
        flag_state=payload.flag_state,
        callsign=payload.callsign,
        verification_status=payload.verification_status,
        verified_at=payload.verified_at.replace(tzinfo=None) if payload.verified_at and payload.verified_at.tzinfo else payload.verified_at,
    )
    db.add(vessel)
    await db.commit()
    await db.refresh(vessel)
    return VesselResponse.model_validate(vessel)
