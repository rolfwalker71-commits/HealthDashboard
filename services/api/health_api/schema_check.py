"""Erkennt eine nicht migrierte Datenbank (neuer Code, alter Aufbau), die sich sonst nur als HTTP 500 zeigt.

Gemeldet wird nur «veraltet»: Kennt der Code den Stand der Datenbank nicht, ist sie neuer (Image-Rollback) und das bleibt erlaubt."""
from functools import lru_cache
from pathlib import Path

from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from .db import session_maker


@lru_cache
def _script() -> ScriptDirectory:
    # Im Repository liegt alembic/ neben dem Paket, im Image im Arbeitsverzeichnis.
    for base in (Path(__file__).resolve().parent.parent, Path.cwd()):
        if (base / "alembic" / "versions").is_dir():
            return ScriptDirectory(str(base / "alembic"))
    raise RuntimeError("Alembic-Verzeichnis nicht gefunden")


async def schema_problem() -> str | None:
    """Verständliche Meldung, wenn Migrationen fehlen, sonst None."""
    script = _script()
    expected = set(script.get_heads())
    async with session_maker()() as db:
        try:
            current = set(await db.scalars(text("SELECT version_num FROM alembic_version")))
        except DBAPIError:  # Tabelle fehlt: noch nie migriert
            current = set()
    known = {r.revision for r in script.walk_revisions()}
    if current == expected or not current <= known:
        return None
    return (f"Datenbank nicht migriert (Stand {', '.join(sorted(current)) or 'leer'}, "
            f"erwartet {', '.join(sorted(expected))}). Bitte scripts/deploy.sh ausführen.")
