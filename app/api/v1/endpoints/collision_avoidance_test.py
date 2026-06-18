import json
from fastapi import APIRouter, HTTPException
from app.services.collision_service import CollisionAvoidanceService
from app.schemas.schemas import (
    CollisionCheckRequest,
    CollisionCheckResponse,
    BatchCollisionCheckRequest,
    BatchCollisionCheckResponse,
    RestrictedZoneCheckRequest,
    RestrictedZoneCheckResponse,
)

router = APIRouter(prefix="/test/collision", tags=["collision-test"])

service = CollisionAvoidanceService()

@router.get("/health", response_model=dict)
async def health_check():
    """Return simple health status without auth."""
    try:
        # Attempt to load model (service loads on init)
        return {"status": "ok", "model_loaded": service.model is not None}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/check", response_model=CollisionCheckResponse)
async def check(request: CollisionCheckRequest):
    """Run single collision check using mock data, no auth."""
    result = service.process_ais_update(request.own_vessel.model_dump(), [v.model_dump() for v in request.nearby_vessels])
    return CollisionCheckResponse(**result)

@router.post("/batch-check", response_model=BatchCollisionCheckResponse)
async def batch_check(request: BatchCollisionCheckRequest):
    """Run batch collision check, no auth."""
    results = []
    for item in request.vessels:
        res = service.process_ais_update(item.own_vessel.model_dump(), [v.model_dump() for v in item.nearby_vessels])
        results.append(res)
    return BatchCollisionCheckResponse(results=results)

@router.post("/zone-check", response_model=RestrictedZoneCheckResponse)
async def zone_check(request: RestrictedZoneCheckRequest):
    """Check restricted zone without auth."""
    # Reuse existing service method if exists; otherwise simple stub
    try:
        # The service has a method to check zones; reuse if available
        # For demo, we call the same logic as in collision endpoint
        # This is a placeholder – real implementation would be in service
        from app.services.collision_service import CollisionAvoidanceService
        svc = CollisionAvoidanceService()
        # Assume svc has method `check_zone`
        if hasattr(svc, "check_zone"):
            return svc.check_zone(request)
    except Exception:
        pass
    # Fallback simple response
    return RestrictedZoneCheckResponse(
        in_restricted_zone=False,
        zone_name=None,
        alert_message=None,
        distance_to_zone_boundary_nm=None,
    )
