from datetime import datetime, timezone
from fastapi import APIRouter, Query

from app.core.dependencies import CurrentUserDep
from app.core.config import settings
from app.db.redis import get_redis
from app.schemas.schemas import (
    DensityResponse, OtherVesselResponse,
    TrafficConditionsResponse, ActiveCountResponse,
)
from app.services import traffic_service

router = APIRouter(prefix="/traffic", tags=["Traffic"])


@router.get("/config")
async def get_config():
    """
    Get active AISStream configuration and bounding box coordinates for map setup.
    """
    return {
        "bounding_box_raw": settings.AIS_BOUNDING_BOX,
        "bounding_box_coords": settings.ais_bounding_box_coords,
    }


@router.get("/density", response_model=DensityResponse)
async def get_density(
    min_lat: float = Query(..., ge=-90, le=90),
    min_lon: float = Query(..., ge=-180, le=180),
    max_lat: float = Query(..., ge=-90, le=90),
    max_lon: float = Query(..., ge=-180, le=180),
):
    """
    Get vessel density heatmap for public map (anonymous access).
    
    Returns grid cells with vessel counts for visualizing traffic density.
    """
    redis = await get_redis()
    return await traffic_service.get_density(redis, min_lat, min_lon, max_lat, max_lon)


@router.get("/other-vessels", response_model=list[OtherVesselResponse])
async def get_other_vessels(
    min_lat: float = Query(..., ge=-90, le=90),
    min_lon: float = Query(..., ge=-180, le=180),
    max_lat: float = Query(..., ge=-90, le=90),
    max_lon: float = Query(..., ge=-180, le=180),
):
    """
    Get all vessels in bounding box for public map (anonymous access).
    
    Returns all vessels (no filtering) for unregistered visitors.
    """
    redis = await get_redis()
    return await traffic_service.get_other_vessels(redis, min_lat, min_lon, max_lat, max_lon, fleet_mmsis=[])


@router.get("/conditions", response_model=TrafficConditionsResponse)
async def get_conditions():
    """
    Get active conditions and vessel count for public map (anonymous access).
    """
    redis = await get_redis()
    count = await traffic_service.get_active_vessel_count(redis)
    return TrafficConditionsResponse(
        active_vessel_count=count,
        region="Nigerian Waters (Gulf of Guinea)",
    )


@router.get("/active-count", response_model=ActiveCountResponse)
async def get_active_count():
    """
    Get count of active vessels in system for public map (anonymous access).
    
    Returns total number of vessels currently reporting positions.
    """
    redis = await get_redis()
    count = await traffic_service.get_active_vessel_count(redis)
    return ActiveCountResponse(
        count=count,
        updated_at=datetime.now(timezone.utc).isoformat(),
    )
