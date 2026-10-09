from fastapi import APIRouter, Depends

from ..config import Settings, get_settings
from ..deps import current_user
from ..models import User

router = APIRouter(tags=["config"])


@router.get("/config")
async def public_config(_: User = Depends(current_user), settings: Settings = Depends(get_settings)) -> dict:
    """Clientkonfiguration ohne Geheimnisse (Karten-Kacheln)."""
    tiles = [settings.map_tile_url] if settings.map_tile_url else []
    return {"map": {"tiles": tiles, "attribution": settings.map_attribution}}
