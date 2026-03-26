from fastapi import APIRouter, HTTPException, status

from app.core.dependencies import DBDep, CurrentUserDep, AdminDep
from app.db.redis import get_redis
from app.schemas.schemas import (
    VerificationSubmitRequest, VerificationStatusResponse,
    AdminVerificationResponse, RejectRequest,
)
from app.services import verification_service
from app.services.vessel_service import get_vessel_by_mmsi

router = APIRouter(tags=["Verification"])


# ── User-facing ───────────────────────────────────────────────────────────────

@router.post(
    "/verification/submit",
    response_model=VerificationStatusResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_verification(
    payload: VerificationSubmitRequest,
    db: DBDep,
    current_user: CurrentUserDep,
):
    # Block if already verified
    existing_vessel = await get_vessel_by_mmsi(db, payload.mmsi)
    if existing_vessel:
        raise HTTPException(status_code=409, detail="Vessel with this MMSI is already verified")

    # Block duplicate pending applications from same user
    already_pending = await verification_service.has_pending_application(
        db, current_user.id, payload.mmsi
    )
    if already_pending:
        raise HTTPException(status_code=409, detail="You already have a pending application for this MMSI")

    # Try to look up AIS static data from Redis
    redis = await get_redis()
    ais_static = await redis.hgetall(f"vessel:{payload.mmsi}:static")
    ais_data = {
        "name": ais_static.get("name"),
        "imo": ais_static.get("imo"),
        "vessel_type": ais_static.get("ship_type"),
        "flag": ais_static.get("flag"),
    } if ais_static else None

    application = await verification_service.create_application(
        db,
        user_id=current_user.id,
        mmsi=payload.mmsi,
        submitted_name=payload.vessel_name,
        ais_data=ais_data,
    )
    return _to_status_response(application)


@router.get("/verification/status/{application_id}", response_model=VerificationStatusResponse)
async def get_verification_status(
    application_id: str,
    db: DBDep,
    current_user: CurrentUserDep,
):
    application = await verification_service.get_application_by_user(
        db, application_id, current_user.id
    )
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    return _to_status_response(application)


# ── Admin-facing ──────────────────────────────────────────────────────────────

@router.get("/admin/verification/pending", response_model=list[AdminVerificationResponse])
async def list_pending(db: DBDep, _admin: AdminDep):
    applications = await verification_service.get_pending_applications(db)
    return [_to_admin_response(a) for a in applications]


@router.post("/admin/verification/{application_id}/approve")
async def approve(application_id: str, db: DBDep, admin: AdminDep):
    application = await verification_service.get_application_by_id(db, application_id)
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    if application.status != "pending":
        raise HTTPException(status_code=409, detail=f"Application is already {application.status}")

    # Pull latest AIS static data if available
    redis = await get_redis()
    ais_static = await redis.hgetall(f"vessel:{application.submitted_mmsi}:static")
    ais_data = {
        "name": ais_static.get("name") or application.ais_name or application.submitted_name,
        "imo": ais_static.get("imo") or application.ais_imo,
        "vessel_type": ais_static.get("ship_type") or application.ais_vessel_type,
        "flag": ais_static.get("flag") or application.ais_flag,
    } if ais_static else None

    vessel = await verification_service.approve_application(
        db, application, reviewed_by=admin.id, ais_data=ais_data
    )

    # Notify the AISStream worker to start tracking this MMSI
    await redis.sadd("active:vessels", application.submitted_mmsi)

    return {"message": "Application approved", "mmsi": vessel.mmsi, "vessel_name": vessel.name}


@router.post("/admin/verification/{application_id}/reject")
async def reject(application_id: str, payload: RejectRequest, db: DBDep, admin: AdminDep):
    application = await verification_service.get_application_by_id(db, application_id)
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    if application.status != "pending":
        raise HTTPException(status_code=409, detail=f"Application is already {application.status}")

    await verification_service.reject_application(db, application, admin.id, payload.reason)
    return {"message": "Application rejected"}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _to_status_response(a) -> VerificationStatusResponse:
    return VerificationStatusResponse(
        id=a.id,
        mmsi=a.submitted_mmsi,
        submitted_name=a.submitted_name,
        ais_name=a.ais_name,
        status=a.status,
        rejection_reason=a.rejection_reason,
        created_at=a.created_at,
        reviewed_at=a.reviewed_at,
    )


def _to_admin_response(a) -> AdminVerificationResponse:
    return AdminVerificationResponse(
        id=a.id,
        mmsi=a.submitted_mmsi,
        submitted_name=a.submitted_name,
        ais_name=a.ais_name,
        status=a.status,
        rejection_reason=a.rejection_reason,
        created_at=a.created_at,
        reviewed_at=a.reviewed_at,
        user_id=a.user_id,
        ais_imo=a.ais_imo,
        ais_vessel_type=a.ais_vessel_type,
        ais_flag=a.ais_flag,
    )
