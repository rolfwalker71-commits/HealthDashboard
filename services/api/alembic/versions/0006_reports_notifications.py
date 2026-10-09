"""Berichte, Benachrichtigungen, Web-Push, Ziele

Revision ID: 0006
Revises: 0004
Create Date: 2026-10-09
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0004"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def _fk(name, col, ref, ondelete="CASCADE"):
    return sa.ForeignKeyConstraint([col], [ref], name=name, ondelete=ondelete)


def upgrade() -> None:
    op.create_table(
        "reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("ai_comment", sa.Text(), nullable=True),
        sa.Column("data_as_of", TS, nullable=True),
        sa.Column("auto_key", sa.String(64), nullable=True),
        _fk("fk_reports_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("id", name="pk_reports"),
        sa.UniqueConstraint("user_id", "auto_key", name="uq_reports_user_auto_key"),
    )
    op.create_index("ix_reports_user_created", "reports", ["user_id", "created_at"])
    op.create_table(
        "report_schedules",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("include_ai", sa.Boolean(), nullable=False),
        sa.Column("last_run_at", TS, nullable=True),
        _fk("fk_report_schedules_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("user_id", "kind", name="pk_report_schedules"),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("read_at", TS, nullable=True),
        _fk("fk_notifications_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
    )
    op.create_index("ix_notifications_user_created", "notifications", ["user_id", "created_at"])
    op.create_table(
        "notification_settings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("push", sa.Boolean(), nullable=False),
        _fk("fk_notification_settings_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("user_id", "kind", name="pk_notification_settings"),
    )
    op.create_table(
        "notification_events",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(128), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        _fk("fk_notification_events_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("user_id", "key", name="pk_notification_events"),
    )
    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint", sa.String(1024), nullable=False),
        sa.Column("p256dh", sa.String(255), nullable=False),
        sa.Column("auth", sa.String(64), nullable=False),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        _fk("fk_push_subscriptions_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("id", name="pk_push_subscriptions"),
        sa.UniqueConstraint("endpoint", name="uq_push_subscriptions_endpoint"),
    )
    op.create_index("ix_push_subscriptions_user_id", "push_subscriptions", ["user_id"])
    op.create_table(
        "goals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("metric", sa.String(96), nullable=False),
        sa.Column("period", sa.String(8), nullable=False),
        sa.Column("target", sa.Float(), nullable=False),
        sa.Column("comparison", sa.String(4), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        _fk("fk_goals_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("id", name="pk_goals"),
    )
    op.create_index("ix_goals_user_id", "goals", ["user_id"])


def downgrade() -> None:
    for t in ("goals", "push_subscriptions", "notification_events", "notification_settings", "notifications",
              "report_schedules", "reports"):
        op.drop_table(t)
