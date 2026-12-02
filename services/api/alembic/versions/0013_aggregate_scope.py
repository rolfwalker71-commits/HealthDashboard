"""Tagesaggregate je Plattform (Schalter «nur iOS / nur Android»)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-02
"""
import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

UNIQUE = "uq_daily_aggregates_user_type_day"


def upgrade() -> None:
    with op.batch_alter_table("daily_aggregates") as t:
        t.add_column(sa.Column("scope", sa.String(16), nullable=False, server_default="all"))
        t.drop_constraint(UNIQUE, type_="unique")
        t.create_unique_constraint(UNIQUE, ["user_id", "type", "day", "scope"])


def downgrade() -> None:
    op.execute("DELETE FROM daily_aggregates WHERE scope <> 'all'")
    with op.batch_alter_table("daily_aggregates") as t:
        t.drop_constraint(UNIQUE, type_="unique")
        t.create_unique_constraint(UNIQUE, ["user_id", "type", "day"])
        t.drop_column("scope")
