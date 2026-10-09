from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import uuid

from ..db import get_session
from ..deps import audit, current_user
from ..models import FamilyMember, User
from ..models_share import SharingGrant
from ..sharing import active_categories, all_categories, shared_family, valid_category_ids

router = APIRouter(prefix="/sharing", tags=["sharing"])


class GrantIn(BaseModel):
    categories: list[str]


def _person(u: User) -> dict:
    return {"id": u.id, "display_name": u.display_name}


@router.get("/categories")
async def categories(_: User = Depends(current_user)):
    return all_categories()


@router.get("/family-members")
async def family_members(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    mine = select(FamilyMember.family_id).where(FamilyMember.user_id == user.id)
    ids = set(await db.scalars(select(FamilyMember.user_id).where(FamilyMember.family_id.in_(mine), FamilyMember.user_id != user.id)))
    users = [u for u in (await db.scalars(select(User).where(User.id.in_(ids), User.is_active.is_(True)))) ] if ids else []
    return [_person(u) for u in sorted(users, key=lambda u: u.display_name.lower())]


@router.get("/grants")
async def my_grants(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    """Freigaben, die ich anderen erteilt habe."""
    rows = list(await db.scalars(select(SharingGrant).where(SharingGrant.owner_id == user.id, SharingGrant.revoked_at.is_(None))))
    by: dict[uuid.UUID, list[str]] = {}
    for r in rows:
        by.setdefault(r.grantee_id, []).append(r.category)
    out = []
    for gid, cats in by.items():
        g = await db.get(User, gid)
        if g:
            out.append({"grantee": _person(g), "categories": sorted(cats)})
    return sorted(out, key=lambda x: x["grantee"]["display_name"].lower())


@router.put("/grants/{grantee_id}")
async def set_grants(grantee_id: uuid.UUID, body: GrantIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    """Setzt die freigegebenen Kategorien für ein Familienmitglied (ersetzt den bisherigen Stand; entfernte werden widerrufen)."""
    if grantee_id == user.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Freigabe an dich selbst ist nicht nötig.")
    grantee = await db.get(User, grantee_id)
    if grantee is None or not grantee.is_active or not await shared_family(db, user.id, grantee_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Freigaben sind nur innerhalb deiner Familie möglich.")
    wanted = set(body.categories)
    unknown = wanted - valid_category_ids()
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unbekannte Kategorie: {sorted(unknown)[0]}")
    now = datetime.now(UTC)
    existing = {g.category: g for g in await db.scalars(select(SharingGrant).where(SharingGrant.owner_id == user.id, SharingGrant.grantee_id == grantee_id))}
    for cat, g in existing.items():
        if cat in wanted:
            if g.revoked_at is not None:
                g.revoked_at, g.created_at = None, now
        elif g.revoked_at is None:
            g.revoked_at = now
    for cat in wanted - set(existing):
        db.add(SharingGrant(owner_id=user.id, grantee_id=grantee_id, category=cat))
    await audit(db, "sharing.updated", user_id=user.id, target_type="user", target_id=str(grantee_id), categories=sorted(wanted))
    await db.commit()
    return {"grantee": _person(grantee), "categories": sorted(wanted)}


@router.delete("/grants/{grantee_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_all(grantee_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> None:
    now = datetime.now(UTC)
    for g in await db.scalars(select(SharingGrant).where(SharingGrant.owner_id == user.id, SharingGrant.grantee_id == grantee_id, SharingGrant.revoked_at.is_(None))):
        g.revoked_at = now
    await audit(db, "sharing.revoked", user_id=user.id, target_type="user", target_id=str(grantee_id))
    await db.commit()


@router.get("/shared-with-me")
async def shared_with_me(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    """Personen, die Daten mit mir teilen (nur wenn wir weiterhin in derselben Familie sind)."""
    owners = set(await db.scalars(select(SharingGrant.owner_id).where(SharingGrant.grantee_id == user.id, SharingGrant.revoked_at.is_(None))))
    out = []
    for oid in owners:
        o = await db.get(User, oid)
        if o and o.is_active and await shared_family(db, oid, user.id):
            out.append({"owner": _person(o), "categories": sorted(await active_categories(db, oid, user.id))})
    return sorted(out, key=lambda x: x["owner"]["display_name"].lower())
