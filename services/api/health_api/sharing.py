"""Zugriffsbereich für Lese-Endpunkte: eigene Daten oder freigegebene Daten eines Familienmitglieds.

Regeln (serverseitig, bei jedem Zugriff geprüft):
- Ohne `owner` gelten immer die eigenen Daten.
- Mit `owner` braucht es eine nicht widerrufene Freigabe des Besitzers an den Anfragenden, und beide müssen
  zur selben Familie gehören. Administratoren haben KEINEN automatischen Zugriff.
- Freigegeben wird je Kategorie (Datengruppe des Katalogs sowie `workout` und `gps`); Routen (GPS) sind eine
  eigene, nie automatisch enthaltene Kategorie.
- Unbekannte Besitzer und fehlende Freigaben liefern dieselbe Antwort (403), damit nichts über andere verraten wird."""
import uuid
from dataclasses import dataclass, field

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .catalog import types_by_id
from .db import get_session
from .deps import current_user
from .models import FamilyMember, User
from .models_share import SharingGrant
from .rls import bind_user

WORKOUT, GPS = "workout", "gps"
VIRTUAL_CATEGORY = {"virtual:sleep": "sleep", "virtual:workout": WORKOUT}
DENIED = "Diese Daten sind nicht für dich freigegeben."


def category_of_type(type_id: str) -> str | None:
    """Freigabekategorie eines Datentyps (Katalog-Gruppe, Workout, Schlaf) oder None, wenn unbekannt."""
    if type_id.startswith("virtual:"):
        for prefix, cat in VIRTUAL_CATEGORY.items():
            if type_id.startswith(prefix):
                return cat
        return None
    spec = types_by_id().get(type_id)
    return None if spec is None else (WORKOUT if spec["group"] == "workout" else spec["group"])


def all_categories() -> list[dict]:
    groups: dict[str, bool] = {}
    for t in types_by_id().values():
        if t["sync"] in ("sync", "adapter") and t["group"] not in ("workout", "profile", "clinical"):
            groups[t["group"]] = groups.get(t["group"], False) or t["sensitive"]
    cats = [{"id": g, "sensitive": s} for g, s in sorted(groups.items())]
    return cats + [{"id": WORKOUT, "sensitive": False}, {"id": GPS, "sensitive": True}]


def valid_category_ids() -> set[str]:
    return {c["id"] for c in all_categories()}


@dataclass
class Scope:
    user: User  # Besitzer der angezeigten Daten
    viewer: User
    categories: set[str] | None = None  # None = alles (eigene Daten)
    _extra: dict = field(default_factory=dict)

    @property
    def is_self(self) -> bool:
        return self.categories is None

    def allows(self, category: str | None) -> bool:
        return self.is_self or (category is not None and category in (self.categories or set()))

    def require(self, category: str | None) -> None:
        if not self.allows(category):
            raise HTTPException(status.HTTP_403_FORBIDDEN, DENIED)

    def require_type(self, type_id: str) -> None:
        self.require(category_of_type(type_id))


async def shared_family(db: AsyncSession, a: uuid.UUID, b: uuid.UUID) -> bool:
    fa = select(FamilyMember.family_id).where(FamilyMember.user_id == a)
    hit = await db.scalar(select(FamilyMember.user_id).where(FamilyMember.user_id == b, FamilyMember.family_id.in_(fa)).limit(1))
    return hit is not None


async def active_categories(db: AsyncSession, owner: uuid.UUID, grantee: uuid.UUID) -> set[str]:
    rows = await db.scalars(select(SharingGrant.category).where(
        SharingGrant.owner_id == owner, SharingGrant.grantee_id == grantee, SharingGrant.revoked_at.is_(None)))
    return set(rows)


async def data_scope(
    owner: uuid.UUID | None = Query(default=None, description="Besitzer freigegebener Daten (Familienmitglied)"),
    user: User = Depends(current_user), db: AsyncSession = Depends(get_session),
) -> Scope:
    if owner is None or owner == user.id:
        return Scope(user=user, viewer=user)
    target = await db.get(User, owner)
    cats = await active_categories(db, owner, user.id) if target and target.is_active else set()
    if target is None or not target.is_active or not cats or not await shared_family(db, owner, user.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, DENIED)
    await bind_user(db, target.id)  # lesender Zugriff auf Daten des Besitzers
    return Scope(user=target, viewer=user, categories=cats)
