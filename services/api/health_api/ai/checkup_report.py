"""KI-Bericht zum Check-up: formuliert bereits berechnete Befunde als kurzen persönlichen Text. Wirft nie eine Ausnahme nach aussen.

Die Zahlen und Befunde kommen aus `health_api.checkup` (regelbasiert); die KI formuliert nur. Es gehen nur diese aggregierten
Befunde an den Anbieter (keine Rohdaten, keine Namen). Aufruf nur mit allgemeiner KI-Zustimmung."""
import logging
import re

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User
from . import service
from .agent import dump_json, system_prompt
from .coach import COACH_PROMPT

log = logging.getLogger("health_api.ai")
MAX_DATA_CHARS = 10_000

TASK = """Task: Write a short personal check-up report for the user from the findings (JSON) below, which the app already computed. \
Structure: 1) one or two sentences of orientation, 2) the one to three most important findings in plain words, connected across areas \
where the data supports it (say it is a pattern in the numbers, not a cause), 3) at most three small, concrete steps for today or this \
week, 4) one calm sentence on seeing a doctor if any finding has see_doctor=true. Mention one positive finding if there is one. \
Use ONLY numbers from the JSON, never invent values. No diagnosis, no medication, no diet plans. Under 150 words. \
Plain text only: no Markdown, no headings, no lists with symbols, no illustration markers. Answer without tools in the requested \
language ({language}). Address the user informally."""


def clean(text: str) -> str:
    """Reiner Text: keine Markdown-Zeichen, keine Grafik-Marker."""
    t = re.sub(r"\[\[[^\]]*\]\]", "", text)
    t = re.sub(r"[*_`#>]+", "", t)
    t = re.sub(r"^\s*[-•]\s+", "", t, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


async def generate_checkup_report(db: AsyncSession, user: User, payload: dict, lang: str | None = None) -> str | None:
    """None, wenn KI aus ist, keine Zustimmung vorliegt, kein Modell aktiv ist oder etwas schiefgeht (dann gilt der feste Text).
    Hinweis: Die Nutzung wird mit einem Commit der übergebenen Sitzung festgehalten."""
    try:
        if not (await service.get_consent(db, user)).general:
            return None
        picked = await service.pick_model(db)
        if picked is None:
            return None
        model, provider = picked
        lang = service.lang_of(user, lang)
        text = dump_json(payload)
        if len(text) > MAX_DATA_CHARS:
            text = text[:MAX_DATA_CHARS] + " …(truncated)"
        language = "Swiss Standard German, always 'ss' instead of eszett" if lang == "de" else "English"
        prompt = TASK.format(language=language) + f"\n\nCheck-up findings (JSON):\n{text}"
        r = await service.call_model(db, user, model, provider, system_prompt(user, extra=COACH_PROMPT),
                                     [{"role": "user", "content": prompt}], [], "checkup_report")
        return clean(r.text) or None
    except Exception as e:  # noqa: BLE001 - die Mitteilung darf nie an der KI scheitern
        log.warning("checkup report failed error=%s", type(e).__name__)
        return None
