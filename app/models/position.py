from datetime import datetime
from typing import Optional
from sqlalchemy import BigInteger, String, DateTime, Numeric, Integer, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


class PositionHistory(Base):
    __tablename__ = "position_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    mmsi: Mapped[str] = mapped_column(String(9), ForeignKey("vessels.mmsi"), nullable=False, index=True)
    latitude: Mapped[Optional[float]] = mapped_column(Numeric(10, 7), nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Numeric(10, 7), nullable=True)
    heading: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    speed_over_ground: Mapped[Optional[float]] = mapped_column(Numeric(6, 2), nullable=True)
    navigational_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationship
    vessel: Mapped["Vessel"] = relationship("Vessel", back_populates="position_history")

    __table_args__ = (
        Index("idx_position_history_mmsi_ts", "mmsi", "timestamp"),
    )
