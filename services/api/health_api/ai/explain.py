"""Kurze Erklärungen aus bereits aggregierten Daten (Trendinterpretation) ohne Werkzeug-Schleife."""
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User
from ..models_ai import AiModel, AiProvider
from . import service
from .agent import dump_json, system_prompt
from .tools import ToolContext, ToolError, resolve_type, run_tool

EXPLAIN_TASK = """Task: Explain in 4 to 6 short sentences how the metric developed over the period, based ONLY on the JSON statistics \
below (computed by the app). Say what the numbers show (level, direction of the trend, variability), how reliable that is (number of \
intervals with data versus intervals in range, r2, small samples) and what is missing. No diagnosis, no medical advice, no causes \
presented as facts (correlation is not causation). Do not invent numbers. Answer without tools."""

NO_DATA = {
    "de": "Für diesen Zeitraum liegen keine Daten vor. Ohne Daten ist keine Aussage möglich.",
    "en": "There is no data for this period. Without data no statement is possible.",
}


def auto_interval(start: date, end: date) -> str:
    days = (end - start).days + 1
    return "day" if days <= 60 else "week" if days <= 400 else "month"


async def explain_trend(db: AsyncSession, user: User, model: AiModel, provider: AiProvider, *, metric: str, start: date, end: date,
                        interval: str | None, sensitive: bool, lang: str) -> dict:
    """Wirft ToolError (ungültige/gesperrte Kennzahl) oder GatewayError."""
    ctx = ToolContext(db=db, user=user, sensitive=sensitive, lang=lang)
    resolve_type(ctx, metric)  # Freigabe prüfen (sensible Daten)
    interval = interval or auto_interval(start, end)
    args = {"type": metric, "from": start.isoformat(), "to": end.isoformat(), "interval": interval}
    stats = await run_tool(ctx, "get_stats", args)
    if not stats.ok:
        raise ToolError("invalid_argument", stats.content)
    if '"intervals_with_data":0' in stats.content:
        return {"text": NO_DATA[lang], "used_model": False}
    prompt = f"{EXPLAIN_TASK}\n\nStatistics (JSON):\n{stats.content}"
    r = await service.call_model(db, user, model, provider, system_prompt(user), [{"role": "user", "content": prompt}], [], "explain")
    return {"text": r.text.strip() or NO_DATA[lang], "used_model": True}


__all__ = ["explain_trend", "auto_interval", "dump_json"]
