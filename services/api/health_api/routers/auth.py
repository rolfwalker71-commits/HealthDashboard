import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import Settings, get_settings
from ..db import get_session
from ..deps import audit, client_ip, current_user, get_limiter, validate_password
from ..models import (
    Device, FamilyMember, Invitation, PasswordReset, Session, User, as_utc,
)
from ..ratelimit import RateLimiter
from ..schemas import (
    AcceptInvitationIn, LoginIn, PasswordChangeIn, PasswordResetConfirmIn, RefreshIn,
    TokenOut, UserOut, WebTokenOut,
)
from ..security import (
    create_access_token, hash_password, hash_token, needs_rehash, new_token, verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

# Wird für unbekannte Benutzer verifiziert, damit die Antwortzeit nicht verrät, ob ein Konto existiert.
_DUMMY_HASH = hash_password("dummy-password-for-timing")


async def _issue_tokens(
    db: AsyncSession, user: User, settings: Settings, *,
    chain_id: uuid.UUID | None = None, device_id: uuid.UUID | None = None, user_agent: str | None,
) -> TokenOut:
    chain = chain_id or uuid.uuid4()
    refresh = new_token()
    db.add(
        Session(
            chain_id=chain, user_id=user.id, device_id=device_id,
            refresh_token_hash=hash_token(refresh), user_agent=(user_agent or "")[:255] or None,
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    access, ttl = create_access_token(user.id, chain)
    return TokenOut(access_token=access, refresh_token=refresh, expires_in=ttl, device_id=device_id)


@router.post("/login", response_model=TokenOut)
async def login(
    body: LoginIn, request: Request,
    db: AsyncSession = Depends(get_session),
    limiter: RateLimiter = Depends(get_limiter),
    settings: Settings = Depends(get_settings),
) -> TokenOut:
    email = body.email.lower()
    ip = client_ip(request)
    keys = [f"login:ip:{ip}", f"login:email:{email}"]
    for key in keys:
        if not await limiter.hit(key, settings.login_rate_limit, settings.login_rate_window_seconds):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Zu viele Anmeldeversuche. Bitte später erneut versuchen.",
            )

    user = await db.scalar(select(User).where(User.email == email))
    valid = verify_password(user.password_hash if user else _DUMMY_HASH, body.password)
    if not (user and valid and user.is_active):
        await audit(db, "auth.login_failed", ip=ip, email_hash=hash_token(email)[:12])
        await db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-Mail oder Passwort ist falsch.")

    await limiter.reset(f"login:email:{email}")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)

    device_id = None
    if body.device:
        device = Device(user_id=user.id, last_seen_at=datetime.now(UTC), **body.device.model_dump())
        db.add(device)
        await db.flush()
        device_id = device.id
    tokens = await _issue_tokens(
        db, user, settings, device_id=device_id, user_agent=request.headers.get("user-agent")
    )
    await audit(db, "auth.login", user_id=user.id, ip=ip)
    await db.commit()
    return tokens


@router.post("/refresh", response_model=TokenOut)
async def refresh(
    body: RefreshIn, request: Request,
    db: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TokenOut:
    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Sitzung ungültig oder abgelaufen.")
    now = datetime.now(UTC)
    row = await db.scalar(
        select(Session).where(Session.refresh_token_hash == hash_token(body.refresh_token))
    )
    if row is None:
        raise invalid
    if row.revoked_at is not None:
        # Wiederverwendung eines bereits rotierten Tokens: gesamte Kette widerrufen.
        await db.execute(
            update(Session)
            .where(Session.chain_id == row.chain_id, Session.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await audit(db, "auth.refresh_reuse_detected", user_id=row.user_id, ip=client_ip(request))
        await db.commit()
        raise invalid
    user = await db.get(User, row.user_id)
    device = await db.get(Device, row.device_id) if row.device_id else None
    if (
        as_utc(row.expires_at) <= now or user is None or not user.is_active
        or (device is not None and device.revoked_at is not None)
    ):
        raise invalid

    row.revoked_at = now
    if device:
        device.last_seen_at = now
    tokens = await _issue_tokens(
        db, user, settings, chain_id=row.chain_id, device_id=row.device_id,
        user_agent=request.headers.get("user-agent"),
    )
    await db.commit()
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshIn, db: AsyncSession = Depends(get_session)) -> None:
    row = await db.scalar(
        select(Session).where(Session.refresh_token_hash == hash_token(body.refresh_token))
    )
    if row:
        await db.execute(
            update(Session)
            .where(Session.chain_id == row.chain_id, Session.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
        await db.commit()


@router.post("/accept-invitation", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def accept_invitation(
    body: AcceptInvitationIn, request: Request,
    db: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> User:
    validate_password(body.password, settings)
    inv = await db.scalar(select(Invitation).where(Invitation.token_hash == hash_token(body.token)))
    if inv is None or inv.accepted_at is not None or as_utc(inv.expires_at) <= datetime.now(UTC):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Einladung ungültig oder abgelaufen.")
    if await db.scalar(select(User.id).where(User.email == inv.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Für diese E-Mail existiert bereits ein Konto.")

    user = User(
        email=inv.email, password_hash=hash_password(body.password),
        display_name=body.display_name, role=inv.role,
    )
    db.add(user)
    await db.flush()
    if inv.family_id:
        db.add(FamilyMember(family_id=inv.family_id, user_id=user.id))
    inv.accepted_at = datetime.now(UTC)
    await audit(db, "auth.invitation_accepted", user_id=user.id, ip=client_ip(request))
    await db.commit()
    return user


@router.post("/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def password_reset_confirm(
    body: PasswordResetConfirmIn, request: Request,
    db: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> None:
    validate_password(body.new_password, settings)
    pr = await db.scalar(select(PasswordReset).where(PasswordReset.token_hash == hash_token(body.token)))
    now = datetime.now(UTC)
    if pr is None or pr.used_at is not None or as_utc(pr.expires_at) <= now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Link ungültig oder abgelaufen.")
    user = await db.get(User, pr.user_id)
    assert user is not None
    user.password_hash = hash_password(body.new_password)
    pr.used_at = now
    await db.execute(  # alle Sitzungen beenden
        update(Session).where(Session.user_id == user.id, Session.revoked_at.is_(None)).values(revoked_at=now)
    )
    await audit(db, "auth.password_reset", user_id=user.id, ip=client_ip(request))
    await db.commit()


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: PasswordChangeIn, request: Request,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> None:
    validate_password(body.new_password, settings)
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Das aktuelle Passwort ist falsch.")
    user.password_hash = hash_password(body.new_password)
    await db.execute(
        update(Session).where(Session.user_id == user.id, Session.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await audit(db, "auth.password_changed", user_id=user.id, ip=client_ip(request))
    await db.commit()


# ---------- Web-PWA: Refresh-Token als HttpOnly-Cookie ----------
COOKIE = "hd_refresh"
COOKIE_PATH = "/api/v1/auth/web"


def _require_xhr(request: Request) -> None:
    """CSRF-Schutz: Cross-Site-Formulare können diesen Header nicht setzen (zusätzlich SameSite=Strict)."""
    if request.headers.get("x-requested-with") != "health-web":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Ungültige Anfrage.")


def _set_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        COOKIE, token, max_age=settings.refresh_token_days * 86400, path=COOKIE_PATH,
        httponly=True, secure=settings.cookie_secure, samesite="strict",
    )


@router.post("/web/login", response_model=WebTokenOut)
async def web_login(
    body: LoginIn, request: Request, response: Response,
    db: AsyncSession = Depends(get_session), limiter: RateLimiter = Depends(get_limiter),
    settings: Settings = Depends(get_settings),
) -> WebTokenOut:
    _require_xhr(request)
    tokens = await login(body.model_copy(update={"device": None}), request, db, limiter, settings)
    _set_cookie(response, tokens.refresh_token, settings)
    return WebTokenOut(access_token=tokens.access_token, expires_in=tokens.expires_in)


@router.post("/web/refresh", response_model=WebTokenOut)
async def web_refresh(
    request: Request, response: Response,
    hd_refresh: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_session), settings: Settings = Depends(get_settings),
) -> WebTokenOut:
    _require_xhr(request)
    if not hd_refresh:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nicht angemeldet.")
    try:
        tokens = await refresh(RefreshIn(refresh_token=hd_refresh), request, db, settings)
    except HTTPException:
        response.delete_cookie(COOKIE, path=COOKIE_PATH)
        raise
    _set_cookie(response, tokens.refresh_token, settings)
    return WebTokenOut(access_token=tokens.access_token, expires_in=tokens.expires_in)


@router.post("/web/logout", status_code=status.HTTP_204_NO_CONTENT)
async def web_logout(
    request: Request, response: Response, hd_refresh: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_session),
) -> None:
    _require_xhr(request)
    if hd_refresh:
        await logout(RefreshIn(refresh_token=hd_refresh), db)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)
