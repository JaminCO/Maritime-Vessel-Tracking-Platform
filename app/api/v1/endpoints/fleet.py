from fastapi import APIRouter, HTTPException, status

from app.core.dependencies import DBDep, CurrentUserDep, AdminDep
from app.db.redis import get_redis
from app.schemas.schemas import FleetVesselResponse, FleetStatusResponse, AssignVesselRequest
from app.services import fleet_service
from app.services.vessel_service import get_vessel_by_mmsi

router = APIRouter(prefix="/fleet", tags=["Fleet"])


@router.get("/my-vessels", response_model=list[FleetVesselResponse])
async def get_my_vessels(db: DBDep, current_user: CurrentUserDep):
    redis = await get_redis()
    return await fleet_service.get_user_vessels(db, redis, current_user.id)


@router.get("/my-vessels/status", response_model=FleetStatusResponse)
async def get_my_fleet_status(db: DBDep, current_user: CurrentUserDep):
    redis = await get_redis()
    return await fleet_service.get_fleet_status(db, redis, current_user.id)


@router.post("/assign", status_code=status.HTTP_201_CREATED)
async def assign_vessel(payload: AssignVesselRequest, db: DBDep, admin: AdminDep):
    vessel = await get_vessel_by_mmsi(db, payload.mmsi)
    if not vessel:
        raise HTTPException(status_code=404, detail="Vessel not found in verified vessels")

    assignment = await fleet_service.assign_vessel_to_user(
        db, payload.user_id, payload.mmsi, assigned_by=admin.id
    )
    return {"message": "Vessel assigned successfully", "assignment_id": assignment.id}
