import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, Text, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


class VerificationApplication(Base):
    __tablename__ = "verification_applications"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    submitted_mmsi: Mapped[str] = mapped_column(String(9), nullable=False)
    submitted_name: Mapped[str] = mapped_column(String(100), nullable=False)

    # AIS-fetched data at time of submission
    ais_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ais_imo: Mapped[Optional[str]] = mapped_column(String(7), nullable=True)
    ais_vessel_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    ais_flag: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Review outcome
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|rejected
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=True
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    user: Mapped["User"] = relationship(
        "User", foreign_keys=[user_id], back_populates="verification_applications"
    )
    reviewer: Mapped[Optional["User"]] = relationship("User", foreign_keys=[reviewed_by])

    def __repr__(self) -> str:
        return f"<VerificationApplication mmsi={self.submitted_mmsi} status={self.status}>"
