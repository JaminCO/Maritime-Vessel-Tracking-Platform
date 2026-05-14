from fastapi import APIRouter, HTTPException, status, File, Form, UploadFile, Depends
from typing import Optional
import re

from app.core.dependencies import DBDep, CurrentUserDep
from app.db.redis import get_redis
from app.schemas.schemas import (
    VerificationStatusResponse,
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
    mmsi: str = Form(..., min_length=9, max_length=9),
    vessel_name: str = Form(..., min_length=1, max_length=100),
    db: DBDep = Depends(),
    current_user: CurrentUserDep = Depends(),
    ship_radio_license: Optional[UploadFile] = File(None),
    gmdss_certificate: Optional[UploadFile] = File(None),
    ship_registry_certificate: Optional[UploadFile] = File(None),
):
    """
    Submit vessel for verification with documents.
    
    Automatically approves the vessel and creates fleet assignment.
    Files are accepted but not stored (for future compliance use).
    
    Args:
        mmsi: 9-digit vessel MMSI
        vessel_name: Vessel name
        ship_radio_license: Radio license document (PDF/JPG/PNG, max 5MB)
        gmdss_certificate: GMDSS certificate (PDF/JPG/PNG, max 5MB)
        ship_registry_certificate: Ship registry certificate (PDF/JPG/PNG, max 5MB)
    """
    # Validate MMSI format
    if not re.match(r"^\d{9}$", mmsi):
        raise HTTPException(status_code=422, detail="MMSI must be exactly 9 digits")
    
    # Block if already verified
    existing_vessel = await get_vessel_by_mmsi(db, mmsi)
    if existing_vessel and existing_vessel.verification_status == "verified":
        raise HTTPException(
            status_code=409, 
            detail="Vessel with this MMSI is already verified"
        )

    # Block duplicate pending/approved applications from same user
    existing_app = await verification_service.get_pending_or_approved_by_user(
        db, current_user.id, mmsi
    )
    if existing_app:
        raise HTTPException(
            status_code=409, 
            detail=f"You already have an application for this MMSI (status: {existing_app.status})"
        )

    # Validate files if provided (check mime type and size, but don't store)
    allowed_types = {"application/pdf", "image/jpeg", "image/png"}
    max_size_bytes = 5 * 1024 * 1024  # 5MB
    
    for file_field in [ship_radio_license, gmdss_certificate, ship_registry_certificate]:
        if file_field:
            if file_field.content_type not in allowed_types:
                raise HTTPException(
                    status_code=422,
                    detail=f"Invalid file type: {file_field.filename}. Allowed: PDF, JPG, PNG"
                )
            if file_field.size and file_field.size > max_size_bytes:
                raise HTTPException(
                    status_code=422,
                    detail=f"File too large: {file_field.filename}. Max: 5MB"
                )

    # Try to look up AIS static data from Redis
    redis = await get_redis()
    ais_static = await redis.hgetall(f"vessel:{mmsi}:static")
    ais_data = {
        "name": ais_static.get("name"),
        "imo": ais_static.get("imo"),
        "vessel_type": ais_static.get("ship_type"),
        "flag": ais_static.get("flag"),
    } if ais_static else None

    # Auto-approve application and create vessel + fleet assignment
    application, vessel = await verification_service.auto_approve_application(
        db,
        user_id=current_user.id,
        mmsi=mmsi,
        submitted_name=vessel_name,
        ais_data=ais_data,
    )
    
    # Notify the AISStream worker to start tracking this MMSI
    await redis.sadd("active:vessels", mmsi)

    return _to_status_response(application)


@router.get("/verification/status/{application_id}", response_model=VerificationStatusResponse)
async def get_verification_status(
    application_id: str,
    db: DBDep,
    current_user: CurrentUserDep,
):
    """
    Get verification application status for current user.
    
    Returns pending, approved, or rejected status.
    """
    application = await verification_service.get_application_by_user(
        db, application_id, current_user.id
    )
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")
    return _to_status_response(application)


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
