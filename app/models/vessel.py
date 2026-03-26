from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, Numeric, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


class Vessel(Base):
    __tablename__ = "vessels"

    mmsi: Mapped[str] = mapped_column(String(9), primary_key=True)
    imo: Mapped[Optional[str]] = mapped_column(String(7), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    vessel_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    length_loa: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    breadth: Mapped[Optional[float]] = mapped_column(Numeric(10, 2), nullable=True)
    flag_state: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    callsign: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(20), default="verified")
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    verified_by: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    fleet_assignments: Mapped[list["FleetAssignment"]] = relationship(
        "FleetAssignment", back_populates="vessel"
    )
    position_history: Mapped[list["PositionHistory"]] = relationship(
        "PositionHistory", back_populates="vessel"
    )

    def __repr__(self) -> str:
        return f"<Vessel mmsi={self.mmsi} name={self.name}>"
