import time
from pathlib import Path

import jwt
from fastapi import APIRouter, Depends, HTTPException, status

from ..config import Settings, get_settings
from ..deps import current_user
from ..models import User

router = APIRouter(tags=["config"])


def _mapkit_key(settings: Settings) -> str | None:
    if settings.mapkit_private_key:
        return settings.mapkit_private_key.replace("\\n", "\n")
    if settings.mapkit_private_key_file:
        try:
            return Path(settings.mapkit_private_key_file).read_text()
        except OSError:
            return None
    return None


def mapkit_configured(settings: Settings) -> bool:
    return bool(settings.mapkit_team_id and settings.mapkit_key_id and _mapkit_key(settings))


@router.get("/config")
async def public_config(_: User = Depends(current_user), settings: Settings = Depends(get_settings)) -> dict:
    """Clientkonfiguration ohne Geheimnisse. `provider` ist «apple», wenn MapKit JS eingerichtet ist, sonst «osm»."""
    tiles = [settings.map_tile_url] if settings.map_tile_url else []
    return {"map": {"provider": "apple" if mapkit_configured(settings) else "osm", "tiles": tiles, "attribution": settings.map_attribution}}


@router.get("/config/mapkit-token")
async def mapkit_token(_: User = Depends(current_user), settings: Settings = Depends(get_settings)) -> dict:
    """Kurzlebiges MapKit-JS-Token (ES256, 30 Minuten). Der private Schlüssel verlässt den Server nie."""
    key = _mapkit_key(settings)
    if not (settings.mapkit_team_id and settings.mapkit_key_id and key):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Apple Karten sind nicht eingerichtet.")
    now = int(time.time())
    claims: dict = {"iss": settings.mapkit_team_id, "iat": now, "exp": now + 1800}
    if settings.mapkit_origin:
        claims["origin"] = settings.mapkit_origin
    try:
        token = jwt.encode(claims, key, algorithm="ES256", headers={"kid": settings.mapkit_key_id, "typ": "JWT"})
    except (ValueError, TypeError, jwt.PyJWTError):
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Der Apple-Karten-Schlüssel ist ungültig.") from None
    return {"token": token, "expires_in": 1800}
