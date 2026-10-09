"""KI-Integration: Anbieter, Modelle, Einstellungen, Konversationen, Nutzung, Zustimmungen

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-09
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def _fk(name, col, ref, ondelete="CASCADE"):
    return sa.ForeignKeyConstraint([col], [ref], name=name, ondelete=ondelete)


def upgrade() -> None:
    op.create_table(
        "ai_providers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("base_url", sa.String(500), nullable=True),
        sa.Column("api_key_encrypted", sa.Text(), nullable=True),
        sa.Column("api_key_last4", sa.String(8), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ai_providers"),
    )
    op.create_table(
        "ai_models",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.String(200), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("price_input_per_mtok", sa.Float(), nullable=True),
        sa.Column("price_output_per_mtok", sa.Float(), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        _fk("fk_ai_models_provider_id_ai_providers", "provider_id", "ai_providers.id"),
        sa.PrimaryKeyConstraint("id", name="pk_ai_models"),
        sa.UniqueConstraint("provider_id", "model_id", name="uq_ai_models_provider_model"),
    )
    op.create_index("ix_ai_models_provider_id", "ai_models", ["provider_id"])
    op.create_table(
        "ai_settings",
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.PrimaryKeyConstraint("key", name="pk_ai_settings"),
    )
    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        _fk("fk_ai_conversations_user_id_users", "user_id", "users.id"),
        _fk("fk_ai_conversations_model_id_ai_models", "model_id", "ai_models.id", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_ai_conversations"),
    )
    op.create_index("ix_ai_conversations_user_id", "ai_conversations", ["user_id"])
    op.create_table(
        "ai_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tool_calls", sa.JSON(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        _fk("fk_ai_messages_conversation_id_ai_conversations", "conversation_id", "ai_conversations.id"),
        sa.PrimaryKeyConstraint("id", name="pk_ai_messages"),
    )
    op.create_index("ix_ai_messages_conversation_id", "ai_messages", ["conversation_id"])
    op.create_table(
        "ai_usage",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=True),
        sa.Column("model_name", sa.String(200), nullable=False),
        sa.Column("provider_kind", sa.String(16), nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost", sa.Float(), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        _fk("fk_ai_usage_user_id_users", "user_id", "users.id"),
        _fk("fk_ai_usage_model_id_ai_models", "model_id", "ai_models.id", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_ai_usage"),
    )
    op.create_index("ix_ai_usage_user_id", "ai_usage", ["user_id"])
    op.create_index("ix_ai_usage_created_at", "ai_usage", ["created_at"])
    op.create_table(
        "ai_consents",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("general_at", TS, nullable=True),
        sa.Column("sensitive_at", TS, nullable=True),
        sa.Column("revoked_at", TS, nullable=True),
        sa.Column("version", sa.String(16), nullable=False),
        _fk("fk_ai_consents_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("user_id", name="pk_ai_consents"),
    )


def downgrade() -> None:
    for t in ("ai_consents", "ai_usage", "ai_messages", "ai_conversations", "ai_settings", "ai_models", "ai_providers"):
        op.drop_table(t)
