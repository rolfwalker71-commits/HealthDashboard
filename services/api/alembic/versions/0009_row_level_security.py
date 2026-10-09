"""Row-Level-Security: Rechte für die Rolle health_app und Richtlinien je Benutzertabelle (nur PostgreSQL)

Revision ID: 0009
Revises: 0008
Create Date: 2026-10-09
"""
from alembic import op

from health_api.rls import policy_sql, rls_tables

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

ROLE = "health_app"


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in rls_tables():
        for stmt in policy_sql(table):
            op.execute(stmt)
    # Die Rolle wird von infrastructure/postgres/init-roles.sh angelegt; ohne sie (z. B. Tests) entfallen die Rechte.
    op.execute(
        f"""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROLE}') THEN
            GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {ROLE};
        END IF; END $$"""
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in rls_tables():
        op.execute(f"DROP POLICY IF EXISTS user_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
