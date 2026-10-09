"""Datenexport und vollständige Löschung eines Benutzerkontos.

Der Export ist generisch: Er folgt den Fremdschlüsseln von `users` aus und enthält damit auch Tabellen späterer
Phasen automatisch. Geheimnisse (Passwort-Hashes, Token-Hashes, API-Schlüssel, Push-Schlüssel) werden nie exportiert."""
import asyncio
import json
import logging
import tempfile
import uuid
import zipfile
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Table, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from . import __version__
from .models import Base, User

log = logging.getLogger("health_api.account")

SECRET_COLUMNS = {"password_hash", "refresh_token_hash", "token_hash", "api_key_encrypted", "p256dh", "auth", "endpoint", "voltages_enc"}
SKIP_TABLES = {"system_settings", "invitations", "password_resets", "alembic_version", "families", "ai_providers", "ai_models", "ai_settings"}
# Tabellen, deren Besitzerspalte nicht `user_id` heisst
OWNER_COLUMN = {"sharing_grants": "owner_id"}


def _json_default(v: object):
    if isinstance(v, datetime | date):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, bytes):
        return None
    return str(v)


def _owned_filter(table: Table, user_id: uuid.UUID, tables: dict[str, Table], seen: tuple[str, ...] = ()) -> ColumnElement[bool] | None:
    """Bedingung «Zeile gehört dem Benutzer» oder None, wenn die Tabelle nicht benutzerbezogen ist."""
    if table.name in SKIP_TABLES or table.name in seen:
        return None
    if table.name == "users":
        return table.c.id == user_id
    col = OWNER_COLUMN.get(table.name, "user_id")
    if col in table.c:
        return table.c[col] == user_id
    for fk in table.foreign_keys:
        parent = fk.column.table
        cond = _owned_filter(parent, user_id, tables, (*seen, table.name))
        if cond is not None:
            return table.c[fk.parent.name].in_(select(parent.c[fk.column.name]).where(cond))
    return None


def exportable_tables() -> list[Table]:
    tables = {t.name: t for t in Base.metadata.sorted_tables}
    probe = uuid.uuid4()
    return [t for t in tables.values() if _owned_filter(t, probe, tables) is not None]


async def build_export(db: AsyncSession, user: User) -> tuple[Path, dict[str, int]]:
    """Schreibt ein ZIP mit je einer JSON-Lines-Datei pro Tabelle in eine temporäre Datei."""
    tables = {t.name: t for t in Base.metadata.sorted_tables}
    counts: dict[str, int] = {}
    tmp = tempfile.NamedTemporaryFile(prefix="health-export-", suffix=".zip", delete=False)
    tmp.close()
    with zipfile.ZipFile(tmp.name, "w", zipfile.ZIP_DEFLATED) as z:
        for t in exportable_tables():
            cond = _owned_filter(t, user.id, tables)
            cols = [c for c in t.c if c.name not in SECRET_COLUMNS]
            names = [c.name for c in cols]
            n = 0
            out = None  # Datei im ZIP wird erst beim ersten Datensatz angelegt (keine leeren Tabellen)
            result = await db.stream(select(*cols).where(cond).execution_options(yield_per=2000))
            async for chunk in result.partitions(2000):
                if out is None:
                    out = z.open(f"{t.name}.jsonl", "w", force_zip64=True)
                out.write("".join(json.dumps(dict(zip(names, row, strict=True)), default=_json_default, ensure_ascii=False) + "\n" for row in chunk).encode())
                n += len(chunk)
                await asyncio.sleep(0)  # andere Anfragen nicht blockieren
            if out is not None:
                out.close()
                counts[t.name] = n
        manifest = {"exported_at": datetime.now(UTC).isoformat(), "user_id": str(user.id), "app_version": __version__, "tables": counts}
        z.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        z.writestr("LIESMICH.txt", (
            "Export deiner Daten (Health Analytics)\n\nJede Datei *.jsonl enthält eine Tabelle, ein JSON-Objekt pro Zeile. "
            "Zeitangaben sind ISO 8601 in UTC. Passwörter, Token und Schlüssel sind nie enthalten.\n"
            "Rohdaten aus Apple Health bleiben zusätzlich in der Health-App auf deinem iPhone.\n"))
    return Path(tmp.name), counts


def append_ledger(path: str, user_id: uuid.UUID) -> bool:
    """Hängt eine Zeile an das Löschprotokoll an. Gibt False zurück, wenn kein Protokoll konfiguriert/schreibbar ist."""
    if not path:
        return False
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"user_id": str(user_id), "deleted_at": datetime.now(UTC).isoformat()}) + "\n")
        return True
    except OSError:
        log.warning("Löschprotokoll nicht schreibbar")
        return False


async def delete_user(db: AsyncSession, user_id: uuid.UUID) -> bool:
    res = await db.execute(delete(User).where(User.id == user_id))
    return bool(res.rowcount)


async def apply_ledger(db: AsyncSession, path: str) -> int:
    """Wendet das Löschprotokoll erneut an (nach Wiederherstellung eines Backups). Gibt die Zahl gelöschter Konten zurück."""
    n = 0
    p = Path(path)
    if not p.exists():
        return 0
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            uid = uuid.UUID(json.loads(line)["user_id"])
        except (ValueError, KeyError, json.JSONDecodeError):
            continue
        if await delete_user(db, uid):
            n += 1
    await db.commit()
    return n


async def active_admin_count(db: AsyncSession) -> int:
    return await db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.is_active.is_(True))) or 0
