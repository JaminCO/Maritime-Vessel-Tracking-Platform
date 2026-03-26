"""Initial schema — all tables

Revision ID: 0001_initial
Revises:
Create Date: 2025-01-01 00:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enable PostGIS (requires PostGIS to be installed on the DB server)
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    # users
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(50), nullable=False, server_default="fleet_operator"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # vessels
    op.create_table(
        "vessels",
        sa.Column("mmsi", sa.String(9), primary_key=True),
        sa.Column("imo", sa.String(7), nullable=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("vessel_type", sa.String(50), nullable=True),
        sa.Column("length_loa", sa.Numeric(10, 2), nullable=True),
        sa.Column("breadth", sa.Numeric(10, 2), nullable=True),
        sa.Column("flag_state", sa.String(50), nullable=True),
        sa.Column("callsign", sa.String(20), nullable=True),
        sa.Column("verification_status", sa.String(20), server_default="verified"),
        sa.Column("verified_at", sa.DateTime, nullable=True),
        sa.Column("verified_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )

    # verification_applications
    op.create_table(
        "verification_applications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("submitted_mmsi", sa.String(9), nullable=False),
        sa.Column("submitted_name", sa.String(100), nullable=False),
        sa.Column("ais_name", sa.String(100), nullable=True),
        sa.Column("ais_imo", sa.String(7), nullable=True),
        sa.Column("ais_vessel_type", sa.String(50), nullable=True),
        sa.Column("ais_flag", sa.String(50), nullable=True),
        sa.Column("status", sa.String(20), server_default="pending"),
        sa.Column("rejection_reason", sa.Text, nullable=True),
        sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )

    # fleet_assignments
    op.create_table(
        "fleet_assignments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("mmsi", sa.String(9), sa.ForeignKey("vessels.mmsi"), nullable=False),
        sa.Column("assigned_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("assigned_by", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
    )

    # position_history
    op.create_table(
        "position_history",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("mmsi", sa.String(9), sa.ForeignKey("vessels.mmsi"), nullable=False),
        sa.Column("latitude", sa.Numeric(10, 7), nullable=True),
        sa.Column("longitude", sa.Numeric(10, 7), nullable=True),
        sa.Column("heading", sa.Integer, nullable=True),
        sa.Column("speed_over_ground", sa.Numeric(6, 2), nullable=True),
        sa.Column("navigational_status", sa.String(50), nullable=True),
        sa.Column("timestamp", sa.DateTime, nullable=False),
        sa.Column("received_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("ix_position_history_mmsi", "position_history", ["mmsi"])
    op.create_index("ix_position_history_timestamp", "position_history", ["timestamp"])
    op.create_index("idx_position_history_mmsi_ts", "position_history", ["mmsi", "timestamp"])

    # audit_logs
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(100), nullable=False),
        sa.Column("entity_type", sa.String(50), nullable=True),
        sa.Column("entity_id", sa.String(100), nullable=True),
        sa.Column("extra_data", JSONB, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("position_history")
    op.drop_table("fleet_assignments")
    op.drop_table("verification_applications")
    op.drop_table("vessels")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
