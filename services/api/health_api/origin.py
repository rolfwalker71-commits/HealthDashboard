"""Herkunft der Daten (Plattform) und Zusammenführen von Workouts, die über beide Plattformen ankommen."""
from collections.abc import Iterable

from .models import Device, Workout, as_utc

APPLE, GOOGLE = "apple_health", "health_connect"


def origin_for(device: Device) -> str:
    """Die Herkunft bestimmt der Server aus der Geräteplattform, nicht der Client."""
    return GOOGLE if device.platform == "android" else APPLE


NAMES = {APPLE: "Apple Health", GOOGLE: "Health Connect"}


def source_names(origins: Iterable[str]) -> str:
    return ", ".join(NAMES[o] for o in union(origins))


def union(values: Iterable[str | None]) -> list[str]:
    """Vereinigt Herkunftsangaben (auch kommagetrennte aus den Tagesaggregaten) in fester Reihenfolge."""
    found = {o for v in values if v for o in v.split(",")}
    return [o for o in (APPLE, GOOGLE) if o in found]


def _same_session(a: Workout, b: Workout) -> bool:
    """Gleiches Training: Überschneidung von mindestens der Hälfte des kürzeren Eintrags."""
    overlap = (min(as_utc(a.end_at), as_utc(b.end_at)) - max(as_utc(a.start_at), as_utc(b.start_at))).total_seconds()
    shorter = min((as_utc(w.end_at) - as_utc(w.start_at)).total_seconds() for w in (a, b))
    return shorter > 0 and overlap >= shorter / 2


def _detail(w: Workout) -> tuple:
    return (w.has_route, sum(v is not None for v in (w.distance_m, w.energy_kcal, w.avg_hr, w.elevation_gain_m)),
            w.origin == APPLE, str(w.id))


def merge_workouts(rows: Iterable[Workout]) -> list[Workout]:
    """Behält je Training den ausführlichsten Eintrag; `origins` nennt alle Plattformen. Zusammengeführt wird
    nur ÜBER Plattformen hinweg, innerhalb einer Plattform bleibt alles wie geliefert. Reihenfolge bleibt erhalten."""
    items = list(rows)
    keep: list[Workout] = []
    for w in sorted(items, key=_detail, reverse=True):
        twin = next((k for k in keep if w.origin not in k.origins and _same_session(k, w)), None)
        if twin is None:
            w.merged_origins = [w.origin]
            keep.append(w)
        else:
            twin.merged_origins = union([*twin.origins, w.origin])
    kept = {id(w) for w in keep}
    return [w for w in items if id(w) in kept]
