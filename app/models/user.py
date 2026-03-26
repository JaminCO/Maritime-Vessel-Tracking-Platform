import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), nullable=False, default="fleet_operator")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    verification_applications: Mapped[list["VerificationApplication"]] = relationship(
        "VerificationApplication", foreign_keys="VerificationApplication.user_id", back_populates="user"
    )
    fleet_assignments: Mapped[list["FleetAssignment"]] = relationship(
        "FleetAssignment", foreign_keys="FleetAssignment.user_id", back_populates="user"
    )

    def __repr__(self) -> str:
        return f"<User {self.email} role={self.role}>"
