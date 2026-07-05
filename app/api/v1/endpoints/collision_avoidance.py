"""
collision_avoidance.py — NIMASA Maritime Collision Avoidance Endpoints
========================================================================
API endpoints for real-time collision threat detection and steering recommendations.
"""

import logging
import time
from fastapi import APIRouter, HTTPException

from app.schemas.schemas import (
    CollisionCheckRequest,
    CollisionCheckResponse,
    RestrictedZoneCheckRequest,
    RestrictedZoneCheckResponse,
    BatchCollisionCheckRequest,
    BatchCollisionCheckResponse,
)
from app.services.collision_service import CollisionAvoidanceService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/collision-avoidance", tags=["Collision Avoidance"])

# Initialize service (singleton)
_service = None


def get_service() -> CollisionAvoidanceService:
    """Get or initialize collision avoidance service."""
    global _service
    if _service is None:
        _service = CollisionAvoidanceService()
    return _service


# ──────────────────────────────────────────────────────────────────────────────
# MAIN ENDPOINTS
# ──────────────────────────────────────────────────────────────────────────────


@router.get("/health")
async def health():
    """Liveness probe — model status."""
    service = get_service()
    return {
        "status": "ok",
        "model_loaded": service.model is not None,
        "version": "1.0.0",
    }


@router.post("/check", response_model=CollisionCheckResponse)
async def check_collision(request: CollisionCheckRequest) -> CollisionCheckResponse:
    """
    Main endpoint — Analyze collision risk for own vessel against nearby threats.

    Returns CRI (Collision Risk Index) and PPO steering recommendation.
    """
    try:
        service = get_service()

        # Validate own vessel data
        if request.own_vessel.speed < 0 or request.own_vessel.heading < 0:
            raise HTTPException(status_code=422, detail="Invalid vessel data")

        # Process through collision avoidance
        result = service.process_ais_update(
            own_vessel=request.own_vessel.model_dump(),
            all_nearby_vessels=[v.model_dump() for v in request.nearby_vessels],
        )

        return CollisionCheckResponse(**result)

    except Exception as e:
        logger.error(f"Collision check failed: {e}", exc_info=True)
        return CollisionCheckResponse(
            threat_detected=False,
            threats_count=0,
            cri=0.0,
            error=True,
            alert=str(e),
        )


@router.post("/batch-check", response_model=BatchCollisionCheckResponse)
async def batch_collision_check(
    request: BatchCollisionCheckRequest,
) -> BatchCollisionCheckResponse:
    """
    Batch endpoint — Check multiple vessels for collision threats.

    Processes each vessel independently and returns results array.
    """
    try:
        service = get_service()
        start_time = time.time()

        results = []
        for collision_check in request.vessels:
            result = service.process_ais_update(
                own_vessel=collision_check.own_vessel.model_dump(),
                all_nearby_vessels=[
                    v.model_dump() for v in collision_check.nearby_vessels
                ],
            )
            results.append(result)

        processing_time_ms = (time.time() - start_time) * 1000

        return BatchCollisionCheckResponse(
            results=results, processing_time_ms=processing_time_ms
        )

    except Exception as e:
        logger.error(f"Batch collision check failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ──────────────────────────────────────────────────────────────────────────────
# NIGERIAN RESTRICTED ZONES
# ──────────────────────────────────────────────────────────────────────────────

# Zone definitions for Nigerian maritime waters
ZONES = {
    "non_trawling": {
        "name": "Non-Trawling Zone",
        "description": "Non-Trawling Zone — 5nm coastal buffer",
        "alert_message": "Restricted Area: Fishing prohibited within 5nm of shore",
        "vessel_types": [30],
        "radius_nm": 5.0,
        "coastal_points": [
            {"name": "Western Border", "lat": 6.3000, "lon": 2.8167},
            {"name": "Lagos Entrance", "lat": 6.3333, "lon": 3.3333},
            {"name": "Escravos", "lat": 5.7500, "lon": 4.9167},
            {"name": "Bonny Entrance", "lat": 4.3500, "lon": 7.1667},
            {"name": "Eastern Border", "lat": 4.5000, "lon": 8.4000},
        ],
    },
    "oil_gas": {
        "name": "Oil & Gas Infrastructure",
        "description": "Oil & Gas Infrastructure — 500m safety zone",
        "alert_message": "Restricted Area: 500m safety zone around oil infrastructure",
        "vessel_types": list(range(70, 90)),
        "radius_nm": 0.27,  # ~500m
        "assets": [
            {"name": "Bonga FPSO", "lat": 4.5500, "lon": 4.6167},
            {"name": "Agbami FPSO", "lat": 3.4667, "lon": 4.5500},
            {"name": "Akpo FPSO", "lat": 3.1167, "lon": 6.8333},
            {"name": "Erha FPSO", "lat": 5.3167, "lon": 4.0500},
            {"name": "Egina FPSO", "lat": 3.2500, "lon": 6.7500},
        ],
    },
}


@router.post("/zone-check", response_model=RestrictedZoneCheckResponse)
async def check_restricted_zone(
    request: RestrictedZoneCheckRequest,
) -> RestrictedZoneCheckResponse:
    """
    Check if vessel is in Nigerian restricted zones.

    Returns zone violation status and alert message if applicable.
    """
    try:
        from app.services.collision_service import haversine_nm

        vessel_lat = request.lat
        vessel_lon = request.lon

        # Determine proximity to the nearest coastal or asset boundary
        nearest_distance = None
        nearest_zone = None
        for zone_id, zone_def in ZONES.items():
            if request.vessel_type and request.vessel_type not in zone_def["vessel_types"]:
                continue

            for point in zone_def.get("assets", []):
                dist = haversine_nm(vessel_lat, vessel_lon, point["lat"], point["lon"])
                if nearest_distance is None or dist < nearest_distance:
                    nearest_distance = dist
                    nearest_zone = zone_def

            for point in zone_def.get("coastal_points", []):
                dist = haversine_nm(vessel_lat, vessel_lon, point["lat"], point["lon"])
                if nearest_distance is None or dist < nearest_distance:
                    nearest_distance = dist
                    nearest_zone = zone_def

        if nearest_distance is not None and nearest_zone is not None:
            radius_nm = float(nearest_zone.get("radius_nm", 5.0))
            tolerance_nm = 0.05

            if nearest_distance > radius_nm + tolerance_nm:
                return RestrictedZoneCheckResponse(
                    in_restricted_zone=False,
                    zone_name=None,
                    alert_message=None,
                    distance_to_zone_boundary_nm=round(nearest_distance, 4),
                    alert_state="Safe",
                )

            if abs(nearest_distance - radius_nm) <= tolerance_nm:
                alert_state = "Warning"
            else:
                alert_state = "Breach"

            return RestrictedZoneCheckResponse(
                in_restricted_zone=True,
                zone_name=nearest_zone["name"],
                alert_message=nearest_zone["alert_message"],
                distance_to_zone_boundary_nm=round(nearest_distance, 4),
                alert_state=alert_state,
            )

        # No zone violation
        return RestrictedZoneCheckResponse(
            in_restricted_zone=False,
            zone_name=None,
            alert_message=None,
            distance_to_zone_boundary_nm=round(nearest_distance, 4) if nearest_distance is not None else None,
            alert_state="Safe",
        )

    except Exception as e:
        logger.error(f"Zone check failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/zones")
async def list_restricted_zones():
    """Get all defined Nigerian restricted zones."""
    return {
        "zones": [
            {
                "id": zone_id,
                "name": zone_def["name"],
                "description": zone_def["description"],
                "alert_message": zone_def["alert_message"],
                "vessel_types": zone_def["vessel_types"],
                "radius_nm": zone_def["radius_nm"],
            }
            for zone_id, zone_def in ZONES.items()
        ]
    }
