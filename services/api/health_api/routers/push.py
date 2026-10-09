"""Web-Push (VAPID): öffentlicher Schlüssel, Abos verwalten, Testnachricht."""
from fastapi import APIRouter, Depends, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..models import User
from ..models_notify import PushSubscription
from ..notify import push as pushmod
from ..notify.texts import nt
from ..notify.vapid import get_vapid
from ..reporting.fmt import lang_of
from ..schemas_notify import PushTestOut, SubscribeIn, UnsubscribeIn, VapidKeyOut

router = APIRouter(prefix="/push", tags=["push"])


@router.get("/vapid-public-key", response_model=VapidKeyOut)
async def vapid_public_key(_: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    return VapidKeyOut(public_key=(await get_vapid(db))[0])


@router.post("/subscribe", status_code=status.HTTP_204_NO_CONTENT)
async def subscribe(body: SubscribeIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> None:
    """Legt das Abo an oder aktualisiert es (derselbe Endpunkt gehört immer nur einem Benutzer)."""
    sub = await db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub is None:
        db.add(PushSubscription(user_id=user.id, endpoint=body.endpoint, p256dh=body.keys.p256dh, auth=body.keys.auth,
                                user_agent=body.user_agent))
    else:
        sub.user_id, sub.p256dh, sub.auth, sub.user_agent = user.id, body.keys.p256dh, body.keys.auth, body.user_agent
    await db.commit()


@router.delete("/subscribe", status_code=status.HTTP_204_NO_CONTENT)
async def unsubscribe(body: UnsubscribeIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> None:
    await db.execute(delete(PushSubscription).where(PushSubscription.user_id == user.id, PushSubscription.endpoint == body.endpoint))
    await db.commit()


@router.post("/test", response_model=PushTestOut)
async def test(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    lang = lang_of(user)
    n = await db.scalar(select(func.count()).select_from(PushSubscription).where(PushSubscription.user_id == user.id)) or 0
    delivered = await pushmod.send_to_user(db, user.id, dict(
        title=nt(lang, "push.test.title"), body=nt(lang, "push.test.body"), tag="test", url="/einstellungen"))
    return PushTestOut(subscriptions=n, delivered=delivered)
