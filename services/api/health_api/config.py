from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HEALTH_", env_file=None, extra="ignore")

    database_url: str = "postgresql+asyncpg://health:health@db:5432/health"
    redis_url: str = "redis://redis:6379/0"
    secret_key: str = Field(min_length=32)

    access_token_minutes: int = 15
    refresh_token_days: int = 30
    invitation_days: int = 7
    password_reset_minutes: int = 60
    password_min_length: int = 12

    login_rate_limit: int = 10
    login_rate_window_seconds: int = 900

    # Optionaler erster Administrator (wird nur angelegt, solange keine Benutzer existieren).
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    cookie_secure: bool = True
    # Kartenkacheln für GPS-Routen. Leer = keine Kacheln (Route wird ohne Hintergrundkarte gezeichnet).
    # Hinweis: Der Kartenanbieter sieht den sichtbaren Kartenausschnitt. Für volle Privatsphäre eigenen Tile-Server eintragen.
    map_tile_url: str = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    map_attribution: str = "© OpenStreetMap-Mitwirkende"
    cors_origins: list[str] = []
    environment: str = "production"

    @field_validator("bootstrap_admin_email")
    @classmethod
    def _lower(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else v


@lru_cache
def get_settings() -> Settings:
    return Settings()
