"""Herkunft der Daten (Apple Health / Health Connect) und Record-ID von Health Connect

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-02
"""
import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("health_samples", "workouts"):
        op.add_column(table, sa.Column("origin", sa.String(16), nullable=False, server_default="apple_health"))
        op.add_column(table, sa.Column("source_record_id", sa.String(128), nullable=True))
    op.create_index("ix_health_samples_user_record", "health_samples", ["user_id", "source_record_id"])
    op.add_column("daily_aggregates", sa.Column("origins", sa.String(40), nullable=True))
    # Bisher kam alles von Apple. Die Besitzerrolle der Migration umgeht Row-Level Security.
    op.execute("UPDATE daily_aggregates SET origins = 'apple_health'")


def downgrade() -> None:
    op.drop_column("daily_aggregates", "origins")
    op.drop_index("ix_health_samples_user_record", table_name="health_samples")
    for table in ("health_samples", "workouts"):
        op.drop_column(table, "source_record_id")
        op.drop_column(table, "origin")
