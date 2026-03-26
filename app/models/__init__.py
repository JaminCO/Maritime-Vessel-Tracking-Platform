"""
All ORM models in one place.
Import order matters for Alembic to detect relationships correctly.
"""

from app.db.session import Base  # noqa: F401 — Base must be imported before models

from app.models.user import User  # noqa: F401
from app.models.vessel import Vessel  # noqa: F401
from app.models.verification import VerificationApplication  # noqa: F401
from app.models.fleet import FleetAssignment  # noqa: F401
from app.models.position import PositionHistory  # noqa: F401
from app.models.audit import AuditLog  # noqa: F401
