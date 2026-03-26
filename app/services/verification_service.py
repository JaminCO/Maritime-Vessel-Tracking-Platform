from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.verification import VerificationApplication
from app.models.vessel import Vessel
from app.models.fleet import FleetAssignment
from app.models.audit import AuditLog
from app.services.vessel_service import get_or_create_vessel_from_ais


async def get_pending_applications(db: AsyncSession) -> List[VerificationApplication]:
    result = await db.execute(
        select(VerificationApplication)
        .where(VerificationApplication.status == "pending")
        .order_by(VerificationApplication.created_at.asc())
    )
    return result.scalars().all()


async def get_application_by_id(
    db: AsyncSession, application_id: str
) -> Optional[VerificationApplication]:
    result = await db.execute(
        select(VerificationApplication).where(VerificationApplication.id == application_id)
    )
    return result.scalar_one_or_none()


async def get_application_by_user(
    db: AsyncSession, application_id: str, user_id: str
) -> Optional[VerificationApplication]:
    result = await db.execute(
        select(VerificationApplication)
        .where(VerificationApplication.id == application_id)
        .where(VerificationApplication.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def has_pending_application(db: AsyncSession, user_id: str, mmsi: str) -> bool:
    result = await db.execute(
        select(VerificationApplication)
        .where(VerificationApplication.user_id == user_id)
        .where(VerificationApplication.submitted_mmsi == mmsi)
        .where(VerificationApplication.status == "pending")
    )
    return result.scalar_one_or_none() is not None


async def create_application(
    db: AsyncSession,
    user_id: str,
    mmsi: str,
    submitted_name: str,
    ais_data: Optional[dict] = None,
) -> VerificationApplication:
    app = VerificationApplication(
        user_id=user_id,
        submitted_mmsi=mmsi,
        submitted_name=submitted_name,
        ais_name=ais_data.get("name") if ais_data else None,
        ais_imo=ais_data.get("imo") if ais_data else None,
        ais_vessel_type=ais_data.get("vessel_type") if ais_data else None,
        ais_flag=ais_data.get("flag") if ais_data else None,
        status="pending",
    )
    db.add(app)
    await db.commit()
    await db.refresh(app)
    return app


async def approve_application(
    db: AsyncSession,
    application: VerificationApplication,
    reviewed_by: str,
    ais_data: Optional[dict] = None,
) -> Vessel:
    # Update application
    application.status = "approved"
    application.reviewed_by = reviewed_by
    application.reviewed_at = datetime.now(timezone.utc)

    # Create/update vessel record
    vessel_data = ais_data or {
        "name": application.ais_name or application.submitted_name,
        "imo": application.ais_imo,
        "vessel_type": application.ais_vessel_type,
        "flag": application.ais_flag,
    }
    vessel = await get_or_create_vessel_from_ais(
        db, application.submitted_mmsi, vessel_data, verified_by=reviewed_by
    )

    # Create fleet assignment
    assignment = FleetAssignment(
        user_id=application.user_id,
        mmsi=application.submitted_mmsi,
        assigned_by=reviewed_by,
    )
    db.add(assignment)

    # Write audit log
    log = AuditLog(
        user_id=reviewed_by,
        action="approve_verification",
        entity_type="verification_application",
        entity_id=application.id,
        extra_data={"mmsi": application.submitted_mmsi, "vessel_name": vessel.name},
    )
    db.add(log)

    await db.commit()
    return vessel


async def reject_application(
    db: AsyncSession,
    application: VerificationApplication,
    reviewed_by: str,
    reason: str,
) -> None:
    application.status = "rejected"
    application.reviewed_by = reviewed_by
    application.reviewed_at = datetime.now(timezone.utc)
    application.rejection_reason = reason

    log = AuditLog(
        user_id=reviewed_by,
        action="reject_verification",
        entity_type="verification_application",
        entity_id=application.id,
        extra_data={"mmsi": application.submitted_mmsi, "reason": reason},
    )
    db.add(log)
    await db.commit()
