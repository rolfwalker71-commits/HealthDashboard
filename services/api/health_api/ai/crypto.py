"""Verschlüsselung der Anbieter-Schlüssel (Fernet; Schlüssel per HKDF-SHA256 aus HEALTH_SECRET_KEY)."""
import base64
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ..config import get_settings


@lru_cache
def _fernet_for(secret: str) -> Fernet:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"health-analytics/ai-provider-keys/v1").derive(
        secret.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(key))


def _fernet() -> Fernet:
    return _fernet_for(get_settings().secret_key)


def encrypt_secret(plain: str) -> str:
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str | None) -> str | None:
    """None, wenn nichts gespeichert ist oder der Schlüssel nicht (mehr) entschlüsselt werden kann."""
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def last4(plain: str) -> str:
    return plain[-4:]
