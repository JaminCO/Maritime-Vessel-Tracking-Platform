from datetime import datetime, timezone
from fastapi import APIRouter, Query

from app.core.dependencies import CurrentUserDep, DBDep
from app.db.redis import get_redis
from app.schemas.schemas import (
    DensityResponse, OtherVesselResponse,
    TrafficConditionsResponse, ActiveCountResponse,
)
from app.services import traffic_service, fleet_service

router = APIRouter(prefix="/traffic", tags=["Traffic"])


@router.get("/density", response_model=DensityResponse)
async def get_density(
    current_user: CurrentUserDep,
    min_lat: float = Query(..., ge=-90, le=90),
    min_lon: float = Query(..., ge=-180, le=180),
    max_lat: float = Query(..., ge=-90, le=90),
    max_lon: float = Query(..., ge=-180, le=180),
):
    redis = await get_redis()
    return await traffic_service.get_density(redis, min_lat, min_lon, max_lat, max_lon)


@router.get("/other-vessels", response_model=list[OtherVesselResponse])
async def get_other_vessels(
    db: DBDep,
    current_user: CurrentUserDep,
    min_lat: float = Query(..., ge=-90, le=90),
    min_lon: float = Query(..., ge=-180, le=180),
    max_lat: float = Query(..., ge=-90, le=90),
    max_lon: float = Query(..., ge=-180, le=180),
):
    redis = await get_redis()
    # Exclude the user's own fleet from results
    my_vessels = await fleet_service.get_user_vessels(db, redis, current_user.id)
    fleet_mmsis = [v.mmsi for v in my_vessels]
    return await traffic_service.get_other_vessels(redis, min_lat, min_lon, max_lat, max_lon, fleet_mmsis)


@router.get("/conditions", response_model=TrafficConditionsResponse)
async def get_conditions(current_user: CurrentUserDep):
    redis = await get_redis()
    count = await traffic_service.get_active_vessel_count(redis)
    return TrafficConditionsResponse(
        active_vessel_count=count,
        region="Nigerian Waters (Gulf of Guinea)",
    )


@router.get("/active-count", response_model=ActiveCountResponse)
async def get_active_count(current_user: CurrentUserDep):
    redis = await get_redis()
    count = await traffic_service.get_active_vessel_count(redis)
    return ActiveCountResponse(
        count=count,
        updated_at=datetime.now(timezone.utc).isoformat(),
    )
