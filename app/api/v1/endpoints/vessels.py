from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
import io

from app.core.dependencies import DBDep, CurrentUserDep, AdminDep
from app.db.redis import get_redis
from app.schemas.schemas import VesselDetailResponse, PositionData, PositionHistoryItem, VesselCreateRequest, VesselResponse
from app.services import vessel_service
from app.services.manifest_service import generate_manifest_pdf

router = APIRouter(prefix="/vessels", tags=["Vessels"])


@router.post("/", response_model=VesselResponse, status_code=status.HTTP_201_CREATED)
async def create_vessel(payload: VesselCreateRequest, db: DBDep, admin: AdminDep):
    # Only admins can create vessels directly
    vessel = await vessel_service.create_vessel(db, payload)
    return vessel


@router.get("/{mmsi}", response_model=VesselDetailResponse)
async def get_vessel(mmsi: str, db: DBDep, current_user: CurrentUserDep):
    vessel = await vessel_service.get_vessel_by_mmsi(db, mmsi)
    if not vessel:
        raise HTTPException(status_code=404, detail="Vessel not found")

    redis = await get_redis()
    position = await vessel_service.get_position_from_redis(redis, mmsi)

    return VesselDetailResponse(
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
    )


@router.get("/{mmsi}/position", response_model=PositionData)
async def get_vessel_position(mmsi: str, current_user: CurrentUserDep):
    redis = await get_redis()
    position = await vessel_service.get_position_from_redis(redis, mmsi)
    if not position:
        raise HTTPException(status_code=404, detail="No position data available for this vessel")
    return position


@router.get("/{mmsi}/history", response_model=list[PositionHistoryItem])
async def get_vessel_history(mmsi: str, db: DBDep, current_user: CurrentUserDep, days: int = 7):
    if days < 1 or days > 30:
        raise HTTPException(status_code=400, detail="days must be between 1 and 30")
    history = await vessel_service.get_position_history(db, mmsi, days)
    return history


@router.get("/{mmsi}/manifest")
async def download_manifest(mmsi: str, db: DBDep, current_user: CurrentUserDep):
    vessel = await vessel_service.get_vessel_by_mmsi(db, mmsi)
    if not vessel:
        raise HTTPException(status_code=404, detail="Vessel not found")

    redis = await get_redis()
    position = await vessel_service.get_position_from_redis(redis, mmsi)

    pdf_bytes = generate_manifest_pdf(vessel, position)
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=manifest_{mmsi}.pdf"},
    )
