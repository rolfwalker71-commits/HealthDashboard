import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings
from .models import User
from .security import hash_password

log = logging.getLogger("health_api.bootstrap")


async def ensure_bootstrap_admin(db: AsyncSession, settings: Settings) -> bool:
    """Legt den ersten Administrator an, solange noch kein Benutzer existiert."""
    if not (settings.bootstrap_admin_email and settings.bootstrap_admin_password):
        return False
    if (await db.scalar(select(func.count()).select_from(User))) > 0:
        return False
    if len(settings.bootstrap_admin_password) < settings.password_min_length:
        raise RuntimeError("HEALTH_BOOTSTRAP_ADMIN_PASSWORD ist zu kurz.")
    db.add(
        User(
            email=settings.bootstrap_admin_email,
            password_hash=hash_password(settings.bootstrap_admin_password),
            display_name="Administrator", role="admin",
        )
    )
    await db.commit()
    log.info("Erster Administrator wurde angelegt.")
    return True
