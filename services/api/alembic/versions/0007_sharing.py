"""Familienfreigaben

Revision ID: 0007
Revises: 0004
Create Date: 2026-10-09
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sharing_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("grantee_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name="fk_sharing_grants_owner_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["grantee_id"], ["users.id"], name="fk_sharing_grants_grantee_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_sharing_grants"),
        sa.UniqueConstraint("owner_id", "grantee_id", "category", name="uq_sharing_grants_owner_grantee_category"),
    )
    op.create_index("ix_sharing_grants_grantee_id", "sharing_grants", ["grantee_id"])


def downgrade() -> None:
    op.drop_table("sharing_grants")
