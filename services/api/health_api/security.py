import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .config import get_settings

_hasher = PasswordHasher()  # Argon2id ist der Standard von argon2-cffi
_ALGO = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_access_token(user_id: uuid.UUID, chain_id: uuid.UUID) -> tuple[str, int]:
    s = get_settings()
    ttl = timedelta(minutes=s.access_token_minutes)
    now = datetime.now(UTC)
    payload = {"sub": str(user_id), "sid": str(chain_id), "jti": uuid.uuid4().hex, "iat": now, "exp": now + ttl}
    return jwt.encode(payload, s.secret_key, algorithm=_ALGO), int(ttl.total_seconds())


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token, get_settings().secret_key, algorithms=[_ALGO], options={"require": ["exp", "sub", "sid"]}
    )
