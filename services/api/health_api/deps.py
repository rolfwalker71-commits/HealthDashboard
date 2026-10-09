import uuid
from datetime import UTC, datetime

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings
from .db import get_session
from .models import AuditEvent, Session, User
from .ratelimit import RateLimiter
from .rls import bind_user
from .security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def get_limiter(request: Request) -> RateLimiter:
    return request.app.state.limiter


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def validate_password(password: str, settings: Settings) -> None:
    if len(password) < settings.password_min_length:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Das Passwort muss mindestens {settings.password_min_length} Zeichen lang sein.",
        )


async def audit(
    db: AsyncSession,
    action: str,
    *,
    user_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    ip: str | None = None,
    **details: object,
) -> None:
    db.add(
        AuditEvent(
            user_id=user_id, action=action, target_type=target_type, target_id=target_id,
            ip=ip, details=details,
        )
    )


async def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_session),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Nicht angemeldet.", headers={"WWW-Authenticate": "Bearer"}
    )
    if creds is None:
        raise unauthorized
    try:
        claims = decode_access_token(creds.credentials)
        user_id, chain_id = uuid.UUID(claims["sub"]), uuid.UUID(claims["sid"])
    except (jwt.PyJWTError, ValueError):
        raise unauthorized from None

    now = datetime.now(UTC)
    active = await db.scalar(
        select(Session.id)
        .where(Session.chain_id == chain_id, Session.user_id == user_id)
        .where(Session.revoked_at.is_(None), Session.expires_at > now)
        .limit(1)
    )
    user = await db.get(User, user_id)
    if active is None or user is None or not user.is_active:
        raise unauthorized
    await bind_user(db, user.id)
    return user


async def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administratorrechte erforderlich.")
    return user
