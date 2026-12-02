import importlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy import text

from . import __version__
from .bootstrap import ensure_bootstrap_admin
from .config import get_settings
from .db import get_engine, session_maker
from .platform_filter import PlatformFilter
from .ratelimit import RedisRateLimiter
from .schema_check import schema_problem
from .routers import admin, analysis, auth, dashboards, data, config as config_router, me, sleep, special_read, sync, sync_special, workouts

OPTIONAL_ROUTERS = ("account", "ai", "admin_ai", "reports", "notifications", "goals", "push", "sharing", "insights", "annotations")


def create_app(limiter=None) -> FastAPI:
    settings = get_settings()
    redis: Redis | None = None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal redis
        if limiter is None:
            redis = Redis.from_url(settings.redis_url)
            app.state.limiter = RedisRateLimiter(redis)
        if problem := await schema_problem():
            logging.getLogger(__name__).error(problem)  # nicht abbrechen: /api/health meldet den Grund
        async with session_maker()() as db:
            await ensure_bootstrap_admin(db, settings)
        yield
        if redis:
            await redis.aclose()
        await get_engine().dispose()

    app = FastAPI(
        title="Health Analytics API", version=__version__, lifespan=lifespan,
        docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None,
    )
    if limiter is not None:
        app.state.limiter = limiter
    app.add_middleware(PlatformFilter)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
            allow_methods=["*"], allow_headers=["*"],
        )

    @app.get("/api/health", tags=["system"])
    async def health(response: Response) -> dict[str, str]:
        async with session_maker()() as db:
            await db.execute(text("SELECT 1"))
        if problem := await schema_problem():
            logging.getLogger(__name__).error(problem)
            response.status_code = 503
            return {"status": "schema_outdated", "version": __version__, "detail": problem}
        return {"status": "ok", "version": __version__}

    for name in OPTIONAL_ROUTERS:  # Module der Phase 5; fehlt ein Modul, wird es übersprungen
        try:
            mod = importlib.import_module(f"health_api.routers.{name}")
        except ModuleNotFoundError as e:
            if e.name != f"health_api.routers.{name}":
                raise
            continue
        app.include_router(mod.router, prefix="/api/v1")
    for r in (auth.router, me.router, admin.router, sync.router, sync_special.router, data.router, dashboards.router,
              workouts.router, sleep.router, analysis.router, special_read.router, config_router.router):
        app.include_router(r, prefix="/api/v1")
    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
