"""Geometrie und Auswertung von GPS-Routen (Entfernung, Steigung, Tempo, Splits)."""
import math
from bisect import bisect_left
from dataclasses import dataclass
from datetime import datetime

from .models import as_utc

R = 6_371_008.8  # mittlerer Erdradius in Metern


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


@dataclass
class Pt:
    t: datetime
    lat: float
    lon: float
    alt: float | None
    speed: float | None


def process_route(points: list[Pt], max_points: int = 1500, hr: list[tuple[datetime, float]] | None = None) -> dict:
    """Berechnet Distanz, Höhenmeter, Profile und Splits. `hr` = sortierte (Zeit, Puls)-Paare für die Zuordnung entlang der Route."""
    n = len(points)
    if n == 0:
        return dict(distance_m=0, ascent_m=0, descent_m=0, bounds=None, profile=[], splits=[], coordinates=[])
    cum = [0.0] * n
    for i in range(1, n):
        cum[i] = cum[i - 1] + haversine(points[i - 1].lat, points[i - 1].lon, points[i].lat, points[i].lon)
    t0 = as_utc(points[0].t)

    # Höhenmeter mit Rauschfilter (Hysterese 3 m)
    ascent = descent = 0.0
    ref = None
    for p in points:
        if p.alt is None:
            continue
        if ref is None:
            ref = p.alt
        elif p.alt - ref >= 3:
            ascent += p.alt - ref
            ref = p.alt
        elif ref - p.alt >= 3:
            descent += ref - p.alt
            ref = p.alt

    hr_times = [as_utc(t).timestamp() for t, _ in hr] if hr else []
    def hr_at(t: datetime) -> float | None:
        if not hr_times:
            return None
        ts = as_utc(t).timestamp()
        i = bisect_left(hr_times, ts)
        best = None
        for j in (i - 1, i):
            if 0 <= j < len(hr_times) and abs(hr_times[j] - ts) <= 30:
                if best is None or abs(hr_times[j] - ts) < abs(hr_times[best] - ts):
                    best = j
        return hr[best][1] if best is not None else None

    step = max(1, math.ceil(n / max_points))
    idx = sorted(set(list(range(0, n, step)) + [n - 1]))
    profile = []
    for i in idx:
        p = points[i]
        if p.speed is not None and p.speed >= 0:
            sp = p.speed
        else:
            j = max(0, i - 3)
            dt = (as_utc(p.t) - as_utc(points[j].t)).total_seconds()
            sp = (cum[i] - cum[j]) / dt if dt > 0 else None
        profile.append(dict(d=round(cum[i], 1), t=int((as_utc(p.t) - t0).total_seconds()), alt=p.alt,
                            speed=None if sp is None else round(sp, 3), hr=hr_at(p.t), lat=p.lat, lon=p.lon))

    splits = []
    km, start_i = 1, 0
    for i in range(1, n):
        if cum[i] >= km * 1000:
            dt = (as_utc(points[i].t) - as_utc(points[start_i].t)).total_seconds()
            hrs = [h for h in (hr_at(points[k].t) for k in range(start_i, i + 1, max(1, (i - start_i) // 20))) if h is not None]
            splits.append(dict(km=km, duration_s=dt, pace_s_per_km=dt / ((cum[i] - cum[start_i]) / 1000) if cum[i] > cum[start_i] else None,
                               avg_hr=sum(hrs) / len(hrs) if hrs else None,
                               ascent_m=None))
            km += 1
            start_i = i
    lats, lons = [p.lat for p in points], [p.lon for p in points]
    return dict(
        distance_m=round(cum[-1], 1), ascent_m=round(ascent, 1), descent_m=round(descent, 1),
        bounds=[min(lons), min(lats), max(lons), max(lats)], profile=profile, splits=splits,
        coordinates=[[points[i].lon, points[i].lat] for i in idx],
    )
