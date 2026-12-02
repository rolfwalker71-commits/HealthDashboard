"""Schalter «nur iOS / nur Android / beide»: Die Web-App sendet bei Leseanfragen den Kopf `X-Data-Platform`.

Der Filter wirkt zentral auf alle ORM-Abfragen der Anfrage, damit auch jede Kennzahl (Tagesform, Check-up, Trainings,
Schlaf, Analysen) nur aus den gewählten Daten entsteht. Er gilt nie für Schreibzugriffe, den Worker oder den Datenexport.
Tagesaggregate liegen je Tag als «all» vor; liefern an einem Tag beide Plattformen, zusätzlich je eine Zeile pro Plattform.
Ohne Auswahl werden ausschliesslich die «all»-Zeilen gelesen."""
from contextvars import ContextVar

from sqlalchemy import and_, event, false, or_
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from .models import ActivitySummary, DailyAggregate, EcgRecord, HealthSample, Workout
from .origin import APPLE, GOOGLE

HEADER = b"x-data-platform"
ALL = "all"
# Nur Auswertungen; Anmeldung, Geräte, Synchronisationsstand und Export bleiben ungefiltert.
PREFIXES = tuple(f"/api/v1/{p}" for p in ("data", "workouts", "sleep", "analysis", "insights", "activity", "ecg", "goals"))
UNFILTERED = ("/api/v1/data/platforms",)

selected: ContextVar[str | None] = ContextVar("data_platform", default=None)


@event.listens_for(Session, "do_orm_execute")
def _apply(state: ORMExecuteState) -> None:
    if not state.is_select or state.is_column_load or state.is_relationship_load:
        return
    platform = selected.get()
    day = DailyAggregate.scope == ALL if platform is None else or_(
        DailyAggregate.scope == platform, and_(DailyAggregate.scope == ALL, DailyAggregate.origins == platform))
    options = [with_loader_criteria(DailyAggregate, day, include_aliases=True)]
    if platform is not None:
        options += [with_loader_criteria(HealthSample, HealthSample.origin == platform, include_aliases=True),
                    with_loader_criteria(Workout, Workout.origin == platform, include_aliases=True)]
        if platform == GOOGLE:  # Ringe und EKG gibt es nur von Apple
            options += [with_loader_criteria(m, false(), include_aliases=True) for m in (ActivitySummary, EcgRecord)]
    state.statement = state.statement.options(*options)


class PlatformFilter:
    """Reine ASGI-Middleware, damit die Auswahl im Kontext des Endpunkts sichtbar ist."""

    def __init__(self, app) -> None:  # noqa: ANN001
        self.app = app

    async def __call__(self, scope, receive, send) -> None:  # noqa: ANN001
        value = None
        if scope["type"] == "http" and scope["method"] == "GET":
            path = scope["path"]
            if path.startswith(PREFIXES) and path not in UNFILTERED:
                header = dict(scope["headers"]).get(HEADER, b"").decode("latin-1")
                value = header if header in (APPLE, GOOGLE) else None
        token = selected.set(value)
        try:
            await self.app(scope, receive, send)
        finally:
            selected.reset(token)
