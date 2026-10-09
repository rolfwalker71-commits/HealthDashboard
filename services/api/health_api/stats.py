"""Statistik ohne schwere Abhängigkeiten (Mittelwert, Median, Standardabweichung, Trend, Korrelation)."""
import math
from statistics import mean, median, pstdev


def describe(values: list[float]) -> dict[str, float | int | None]:
    n = len(values)
    if n == 0:
        return dict(n=0, min=None, max=None, mean=None, median=None, sum=None, stddev=None)
    return dict(n=n, min=min(values), max=max(values), mean=mean(values), median=median(values),
                sum=sum(values), stddev=pstdev(values) if n > 1 else 0.0)


def linear_trend(values: list[float | None]) -> dict[str, float | None]:
    """Lineare Regression über den Index der Intervalle (fehlende Werte werden ausgelassen).
    `slope` = Änderung pro Intervall; `change` = Steigung × Spannweite (geschätzte Gesamtänderung)."""
    pts = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(pts) < 3:
        return dict(slope=None, change=None, r2=None)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    mx, my = mean(xs), mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return dict(slope=None, change=None, r2=None)
    sxy = sum((x - mx) * (y - my) for x, y in pts)
    slope = sxy / sxx
    syy = sum((y - my) ** 2 for y in ys)
    r2 = (sxy * sxy) / (sxx * syy) if syy > 0 else 0.0
    return dict(slope=slope, change=slope * (xs[-1] - xs[0]), r2=r2)


def _rank(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def pearson(x: list[float], y: list[float]) -> float | None:
    n = len(x)
    if n < 3:
        return None
    mx, my = mean(x), mean(y)
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    if sx == 0 or sy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True)) / (sx * sy)


def _betacf(a: float, b: float, x: float) -> float:
    tiny, maxit, eps = 1e-30, 300, 3e-12
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = tiny if abs(d) < tiny else d
    d = 1 / d
    h = d
    for m in range(1, maxit + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = tiny if abs(d) < tiny else d
        c = 1 + aa / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = tiny if abs(d) < tiny else d
        c = 1 + aa / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < eps:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return bt * _betacf(a, b, x) / a
    return 1 - bt * _betacf(b, a, 1 - x) / b


def correlation_p_value(r: float, n: int) -> float | None:
    """Zweiseitiger p-Wert für r (t-Verteilung, n-2 Freiheitsgrade). Beschreibt nur die statistische Stärke, keine Kausalität."""
    if n < 4 or abs(r) >= 1:
        return 0.0 if n >= 4 and abs(r) >= 1 else None
    df = n - 2
    t = r * math.sqrt(df / (1 - r * r))
    return _betainc(df / 2, 0.5, df / (df + t * t))


def spearman(x: list[float], y: list[float]) -> float | None:
    return pearson(_rank(x), _rank(y))
