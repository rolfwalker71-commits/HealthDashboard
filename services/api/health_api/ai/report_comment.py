"""Optionaler KI-Kommentar für Berichte. Wirft nie eine Ausnahme nach aussen."""
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..catalog import types_by_id
from ..models import User
from . import service
from .agent import dump_json, system_prompt

log = logging.getLogger("health_api.ai")
MAX_DATA_CHARS = 12_000
SENSITIVE_WORDS = ("menstrual", "cycle", "ecg", "route", "symptom", "mindful", "pregnan", "sexual", "fertil", "contracept", "gps")

TASK = """Task: Write a short commentary for a health report in 5 to 8 clear sentences, based ONLY on the report data (JSON) below, which \
the app already computed. Summarise the key figures, the trends (up/down/stable) and name what is missing or based on few data points. \
Point out uncertainty. No diagnosis, no medical advice, no causal claims (correlation is not causation), no invented numbers. \
Write plain text without headings. Answer without tools in the requested language ({language})."""


def _sensitive_keys() -> set[str]:
    return {i for i, t in types_by_id().items() if t.get("sensitive")}


def scrub(obj: Any, bad: set[str], depth: int = 0) -> Any:
    """Entfernt sensible Schlüssel (Zyklus, Symptome, EKG, Routen …), falls keine Zustimmung für sensible Daten vorliegt."""
    if depth > 8:
        return None
    if isinstance(obj, dict):
        return {k: scrub(v, bad, depth + 1) for k, v in obj.items()
                if str(k) not in bad and not any(w in str(k).lower() for w in SENSITIVE_WORDS)}
    if isinstance(obj, list):
        return [scrub(v, bad, depth + 1) for v in obj[:500] if not (isinstance(v, str) and v in bad)]
    return obj


async def generate_report_comment(db: AsyncSession, user: User, data: dict, lang: str) -> str | None:
    """Fasst bereits berechnete Berichtsdaten zusammen. None, wenn KI aus ist, keine Zustimmung vorliegt oder etwas schiefgeht.
    Hinweis: Die Nutzung wird mit einem Commit der übergebenen Sitzung festgehalten."""
    try:
        consent = await service.get_consent(db, user)
        if not consent.general:
            return None
        picked = await service.pick_model(db)
        if picked is None:
            return None
        model, provider = picked
        lang = service.lang_of(user, lang)
        payload = data if consent.sensitive else scrub(data, _sensitive_keys())
        text = dump_json(payload)
        if len(text) > MAX_DATA_CHARS:
            text = text[:MAX_DATA_CHARS] + " …(truncated)"
        prompt = TASK.format(language="Swiss Standard German, always 'ss' instead of eszett" if lang == "de" else "English") + f"\n\nReport data (JSON):\n{text}"
        r = await service.call_model(db, user, model, provider, system_prompt(user), [{"role": "user", "content": prompt}], [], "report")
        return r.text.strip() or None
    except Exception as e:  # noqa: BLE001 - der Bericht darf nie an der KI scheitern
        log.warning("report comment failed error=%s", type(e).__name__)
        return None
