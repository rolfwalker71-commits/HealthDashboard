"""VAPID-Schlüsselpaar für Web-Push: wird beim ersten Bedarf erzeugt und in `system_settings` abgelegt.
Der private Schlüssel ist mit Fernet verschlüsselt (Schlüssel per HKDF aus HEALTH_SECRET_KEY)."""
import base64

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import SystemSetting

SETTING_KEY = "vapid"


def _fernet() -> Fernet:
    raw = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"health-analytics-vapid", info=b"vapid-private-key").derive(
        get_settings().secret_key.encode())
    return Fernet(base64.urlsafe_b64encode(raw))


def _generate() -> dict[str, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return dict(public=base64.urlsafe_b64encode(pub).rstrip(b"=").decode(), private_enc=_fernet().encrypt(pem).decode())


async def get_vapid(db: AsyncSession) -> tuple[str, str]:
    """Gibt (öffentlicher Schlüssel base64url, privater Schlüssel als PEM) zurück; erzeugt das Paar bei Bedarf."""
    row = await db.get(SystemSetting, SETTING_KEY)
    if row is None:
        try:
            async with db.begin_nested():
                db.add(SystemSetting(key=SETTING_KEY, value=_generate()))
            await db.commit()
        except IntegrityError:  # parallel erzeugt
            await db.rollback()
        row = await db.get(SystemSetting, SETTING_KEY)
    assert row is not None
    return row.value["public"], _fernet().decrypt(row.value["private_enc"].encode()).decode()
