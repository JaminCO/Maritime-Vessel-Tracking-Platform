import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


class FleetAssignment(Base):
    __tablename__ = "fleet_assignments"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    mmsi: Mapped[str] = mapped_column(String(9), ForeignKey("vessels.mmsi"), nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    assigned_by: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=True
    )

    # Relationships
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id], back_populates="fleet_assignments")
    vessel: Mapped["Vessel"] = relationship("Vessel", back_populates="fleet_assignments")

    def __repr__(self) -> str:
        return f"<FleetAssignment user={self.user_id} mmsi={self.mmsi}>"
