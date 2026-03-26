from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import redis.asyncio as aioredis

from app.models.fleet import FleetAssignment
from app.models.vessel import Vessel
from app.schemas.schemas import FleetVesselResponse, FleetStatusResponse, PositionData
from app.services.vessel_service import get_position_from_redis


async def get_user_vessels(
    db: AsyncSession,
    redis: aioredis.Redis,
    user_id: str,
) -> List[FleetVesselResponse]:
    result = await db.execute(
        select(FleetAssignment, Vessel)
        .join(Vessel, FleetAssignment.mmsi == Vessel.mmsi)
        .where(FleetAssignment.user_id == user_id)
        .order_by(FleetAssignment.assigned_at.desc())
    )
    rows = result.all()

    fleet = []
    for assignment, vessel in rows:
        position = await get_position_from_redis(redis, vessel.mmsi)
        fleet.append(
            FleetVesselResponse(
                mmsi=vessel.mmsi,
                imo=vessel.imo,
                name=vessel.name,
                vessel_type=vessel.vessel_type,
                length_loa=vessel.length_loa,
                breadth=vessel.breadth,
                flag_state=vessel.flag_state,
                callsign=vessel.callsign,
                verification_status=vessel.verification_status,
                verified_at=vessel.verified_at,
                position=position,
                assigned_at=assignment.assigned_at,
            )
        )
    return fleet


async def get_fleet_status(
    db: AsyncSession,
    redis: aioredis.Redis,
    user_id: str,
) -> FleetStatusResponse:
    result = await db.execute(
        select(FleetAssignment.mmsi).where(FleetAssignment.user_id == user_id)
    )
    mmsi_list = result.scalars().all()

    total = len(mmsi_list)
    active = 0
    at_anchor = 0
    underway = 0
    unknown = 0

    for mmsi in mmsi_list:
        pos = await get_position_from_redis(redis, mmsi)
        if pos and pos.timestamp:
            active += 1
            nav = await redis.hget(f"vessel:{mmsi}:position", "nav_status") or ""
            if "anchor" in nav.lower():
                at_anchor += 1
            elif "way" in nav.lower() or pos.speed and pos.speed > 0.5:
                underway += 1
            else:
                unknown += 1
        else:
            unknown += 1

    return FleetStatusResponse(
        total=total,
        active=active,
        at_anchor=at_anchor,
        underway=underway,
        unknown=unknown,
    )


async def assign_vessel_to_user(
    db: AsyncSession,
    user_id: str,
    mmsi: str,
    assigned_by: str,
) -> FleetAssignment:
    # Check if already assigned
    result = await db.execute(
        select(FleetAssignment)
        .where(FleetAssignment.user_id == user_id)
        .where(FleetAssignment.mmsi == mmsi)
    )
    existing = result.scalar_one_or_none()
    if existing:
        return existing

    assignment = FleetAssignment(
        user_id=user_id,
        mmsi=mmsi,
        assigned_by=assigned_by,
    )
    db.add(assignment)
    await db.commit()
    await db.refresh(assignment)
    return assignment
