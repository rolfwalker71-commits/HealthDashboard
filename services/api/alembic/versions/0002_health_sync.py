"""HealthKit-Synchronisation: Samples, Stände, Batches, Löschungen, Fehler

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-09
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "health_samples",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("hk_uuid", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(96), nullable=False),
        sa.Column("start_at", TS, nullable=False),
        sa.Column("end_at", TS, nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(32), nullable=True),
        sa.Column("category_value", sa.Integer(), nullable=True),
        sa.Column("source_name", sa.String(120), nullable=True),
        sa.Column("source_bundle", sa.String(160), nullable=True),
        sa.Column("source_device", sa.String(120), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("upload_device_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_health_samples_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["upload_device_id"], ["devices.id"], name="fk_health_samples_upload_device_id_devices", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_health_samples"),
        sa.UniqueConstraint("user_id", "hk_uuid", name="uq_health_samples_user_hk"),
    )
    op.create_index("ix_health_samples_user_type_start", "health_samples", ["user_id", "type", "start_at"])
    op.create_table(
        "sync_states",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("data_type", sa.String(96), nullable=False),
        sa.Column("anchor", sa.Text(), nullable=True),
        sa.Column("history_complete", sa.Boolean(), nullable=False),
        sa.Column("sample_count", sa.BigInteger(), nullable=False),
        sa.Column("deleted_count", sa.BigInteger(), nullable=False),
        sa.Column("last_synced_at", TS, nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_sync_states_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], name="fk_sync_states_device_id_devices", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_sync_states"),
        sa.UniqueConstraint("device_id", "data_type", name="uq_sync_states_device_type"),
    )
    op.create_table(
        "sync_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=False),
        sa.Column("data_type", sa.String(96), nullable=False),
        sa.Column("received_at", TS, nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("inserted_count", sa.Integer(), nullable=False),
        sa.Column("deleted_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_sync_batches_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], name="fk_sync_batches_device_id_devices", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_sync_batches"),
    )
    op.create_index("ix_sync_batches_user_id", "sync_batches", ["user_id"])
    op.create_table(
        "sync_deletions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("hk_uuid", sa.Uuid(), nullable=False),
        sa.Column("data_type", sa.String(96), nullable=False),
        sa.Column("deleted_at", TS, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_sync_deletions_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], name="fk_sync_deletions_device_id_devices", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_sync_deletions"),
    )
    op.create_index("ix_sync_deletions_user_id", "sync_deletions", ["user_id"])
    op.create_table(
        "sync_errors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.Uuid(), nullable=True),
        sa.Column("data_type", sa.String(96), nullable=True),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("occurred_at", TS, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_sync_errors_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], name="fk_sync_errors_device_id_devices", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_sync_errors"),
    )
    op.create_index("ix_sync_errors_user_id", "sync_errors", ["user_id"])


def downgrade() -> None:
    for t in ("sync_errors", "sync_deletions", "sync_batches", "sync_states", "health_samples"):
        op.drop_table(t)
