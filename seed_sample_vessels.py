#!/usr/bin/env python3
"""
Seed sample vessels with different verification statuses for demo/testing.

This script creates:
1. A PENDING vessel application (shows as "pending" in UI)
2. A REJECTED vessel application (shows rejection reason in UI)

Usage:
    python seed_sample_vessels.py
"""

import asyncio
import uuid
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.models.verification import VerificationApplication
from app.models.vessel import Vessel
from app.models.user import User
from app.db.session import Base
from app.core.config import settings


async def seed_data():
    """Create sample vessels with different statuses."""
    
    # Create async engine
    engine = create_async_engine(
        settings.DATABASE_URL,
        echo=False,
        future=True,
    )
    
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    # Create session
    async_session = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session() as session:
        try:
            # Create a demo user if not exists
            demo_user = User(
                id=str(uuid.uuid4()),
                email="demo@maritime.test",
                hashed_password="$2b$12$fakehash",  # Not a real hash
                role="fleet_operator",
            )
            session.add(demo_user)
            await session.flush()
            
            # ─────────────────────────────────────────────────────────────────
            # 1. PENDING VESSEL APPLICATION (legacy, before auto-approval)
            # ─────────────────────────────────────────────────────────────────
            pending_app = VerificationApplication(
                id=str(uuid.uuid4()),
                user_id=demo_user.id,
                submitted_mmsi="111111111",
                submitted_name="MV Pending Vessel",
                ais_name="MV Pending Vessel",
                ais_imo="1234567",
                ais_vessel_type="General Cargo",
                ais_flag="NG",
                status="pending",
                created_at=datetime.now(timezone.utc),
            )
            session.add(pending_app)
            await session.flush()
            print(f"✅ Created PENDING vessel application: {pending_app.submitted_mmsi}")
            
            # ─────────────────────────────────────────────────────────────────
            # 2. REJECTED VESSEL APPLICATION
            # ─────────────────────────────────────────────────────────────────
            rejected_app = VerificationApplication(
                id=str(uuid.uuid4()),
                user_id=demo_user.id,
                submitted_mmsi="222222222",
                submitted_name="MV Rejected Vessel",
                ais_name="MV Rejected Vessel",
                ais_imo="2234567",
                ais_vessel_type="Tanker",
                ais_flag="NG",
                status="rejected",
                rejection_reason="Duplicate MMSI found in system — another user already registered this vessel",
                created_at=datetime.now(timezone.utc),
                reviewed_at=datetime.now(timezone.utc),
            )
            session.add(rejected_app)
            await session.flush()
            print(f"✅ Created REJECTED vessel application: {rejected_app.submitted_mmsi}")
            
            # ─────────────────────────────────────────────────────────────────
            # 3. APPROVED VESSEL WITH FLEET ASSIGNMENT (auto-approved example)
            # ─────────────────────────────────────────────────────────────────
            from app.models.fleet import FleetAssignment
            
            approved_app = VerificationApplication(
                id=str(uuid.uuid4()),
                user_id=demo_user.id,
                submitted_mmsi="333333333",
                submitted_name="MV Auto Approved",
                ais_name="MV Auto Approved",
                ais_imo="3234567",
                ais_vessel_type="Container Ship",
                ais_flag="NG",
                status="approved",
                created_at=datetime.now(timezone.utc),
                reviewed_at=datetime.now(timezone.utc),
            )
            session.add(approved_app)
            
            # Create corresponding vessel
            approved_vessel = Vessel(
                mmsi="333333333",
                name="MV Auto Approved",
                imo="3234567",
                vessel_type="Container Ship",
                flag_state="NG",
                verification_status="verified",
                verified_at=datetime.now(timezone.utc),
            )
            session.add(approved_vessel)
            
            # Create fleet assignment
            assignment = FleetAssignment(
                user_id=demo_user.id,
                mmsi="333333333",
            )
            session.add(assignment)
            await session.flush()
            print(f"✅ Created APPROVED vessel with fleet assignment: {approved_app.submitted_mmsi}")
            
            # Commit all changes
            await session.commit()
            print("\n✨ Seed data created successfully!")
            print(f"\n📊 Demo User: {demo_user.email}")
            print(f"   - PENDING: MMSI 111111111 (MV Pending Vessel)")
            print(f"   - REJECTED: MMSI 222222222 (MV Rejected Vessel) — Reason: Duplicate MMSI")
            print(f"   - APPROVED: MMSI 333333333 (MV Auto Approved)")
            
        except Exception as e:
            await session.rollback()
            print(f"❌ Error: {e}")
            raise
        finally:
            await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_data())
