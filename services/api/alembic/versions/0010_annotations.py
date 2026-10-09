"""Notizen und Ereignisse zu Tagen (annotations) inklusive Row-Level-Security

Revision ID: 0010
Revises: 0009
Create Date: 2026-10-09
"""
import sqlalchemy as sa
from alembic import op

from health_api.rls import policy_sql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "annotations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("note", sa.String(1000), nullable=True),
        sa.Column("color", sa.String(16), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_annotations_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_annotations"),
    )
    op.create_index("ix_annotations_user_day", "annotations", ["user_id", "day"])
    if op.get_bind().dialect.name == "postgresql":
        for stmt in policy_sql("annotations"):
            op.execute(stmt)
        op.execute(
            """DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'health_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON annotations TO health_app;
            END IF; END $$"""
        )


def downgrade() -> None:
    op.drop_index("ix_annotations_user_day", table_name="annotations")
    op.drop_table("annotations")
