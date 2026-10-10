"""PostgreSQL Row-Level Security als zweite Schutzschicht (zusätzlich zur serverseitigen Rechteprüfung).

Idee: Die API verbindet sich mit einer Rolle OHNE Superuser-/BYPASSRLS-Rechte. Jede Transaktion wird mit
`app.user_id` an den Besitzer der gerade bearbeiteten Daten gebunden. Eine Richtlinie je Tabelle erlaubt nur
Zeilen mit passender `user_id`. Selbst eine vergessene WHERE-Klausel im Code kann so keine fremden Daten liefern.
Worker, Migrationen und Backups verwenden die Besitzerrolle (diese umgeht RLS, solange nicht FORCE gesetzt ist)."""
import uuid

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Base

# Tabellen, die bewusst NICHT durch RLS geschützt sind (Anmeldung, Verwaltung oder Zugriff über mehrere Personen)
RLS_EXEMPT = {
    "users", "sessions", "devices", "password_resets", "invitations", "families", "family_members", "audit_events",
    "system_settings", "sharing_grants", "alembic_version",
    # Kindtabellen ohne eigene user_id: nur über ihre geschützte Elterntabelle erreichbar
    "workout_statistics", "route_points", "dashboard_widgets", "ai_messages",
    # Konfiguration der Anbieter gehört der Administration, nicht einzelnen Benutzern
    "ai_providers", "ai_models", "ai_settings",
}


def rls_tables() -> list[str]:
    """Tabellen mit `user_id`, die durch RLS geschützt werden."""
    return sorted(t.name for t in Base.metadata.sorted_tables if "user_id" in t.c and t.name not in RLS_EXEMPT)


def rls_enabled() -> bool:
    return get_settings().rls


def policy_sql(table: str) -> list[str]:
    cond = "user_id = nullif(current_setting('app.user_id', true), '')::uuid"
    return [
        f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
        f"DROP POLICY IF EXISTS user_isolation ON {table}",
        f"CREATE POLICY user_isolation ON {table} USING ({cond}) WITH CHECK ({cond})",
    ]


@event.listens_for(Session, "after_begin")
def _bind_on_begin(session: Session, transaction: object, connection) -> None:  # noqa: ANN001
    uid = session.info.get("rls_user")
    if uid and connection.dialect.name == "postgresql":
        # Mit Platzhalter des SQLAlchemy-Dialekts (nicht «%s»): asyncpg versteht nur seine eigene Schreibweise.
        connection.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": uid})


async def bind_user(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Bindet aktuelle und folgende Transaktionen dieser Sitzung an `user_id` (nur wenn RLS aktiv und PostgreSQL)."""
    if not rls_enabled():
        return
    db.sync_session.info["rls_user"] = str(user_id)
    conn = await db.connection()
    if conn.dialect.name == "postgresql":
        await conn.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": str(user_id)})
