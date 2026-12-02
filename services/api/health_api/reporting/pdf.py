"""PDF-Bericht (A4) mit reportlab. Nur Zeichen der Standardschrift Helvetica (WinAnsi); alles andere wird ersetzt."""
import io
from datetime import date, timedelta

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from ..origin import source_names
from .fmt import fmt_date, fmt_dt, fmt_hours, fmt_num, lang_of, tz_of
from .texts import sport_label, tr

BRAND = colors.HexColor("#0f766e")
GREY = colors.HexColor("#5b6b7f")
LIGHT = colors.HexColor("#e3e8ee")


def winansi(s: object) -> str:
    """Ersetzt Zeichen, die Helvetica/WinAnsi nicht darstellen kann."""
    return str(s).encode("cp1252", "replace").decode("cp1252")


def _p(text: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(winansi(text)), style)


class _NumberedCanvas(rl_canvas.Canvas):
    """Zweiter Durchlauf, damit «Seite n von N» die Gesamtzahl kennt. Kopf/Fuss kommen aus `meta`."""

    meta: dict = {}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._saved: list[dict] = []

    def showPage(self):  # noqa: N802 (reportlab-API)
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._decorate(total)
            super().showPage()
        super().save()

    def _decorate(self, total: int) -> None:
        m = self.meta
        w, h = A4
        self.setFont("Helvetica-Bold", 9)
        self.setFillColor(BRAND)
        self.drawString(2 * cm, h - 1.3 * cm, winansi(m["app"]))
        self.setFillColor(GREY)
        self.setFont("Helvetica", 8)
        self.drawRightString(w - 2 * cm, h - 1.3 * cm, winansi(m["title"]))
        self.setStrokeColor(LIGHT)
        self.line(2 * cm, h - 1.5 * cm, w - 2 * cm, h - 1.5 * cm)
        self.line(2 * cm, 1.9 * cm, w - 2 * cm, 1.9 * cm)
        self.setFont("Helvetica", 7.5)
        self.drawString(2 * cm, 1.5 * cm, winansi(m["footer_line"]))
        self.drawRightString(w - 2 * cm, 1.5 * cm, winansi(m["page"].format(n=self._pageNumber, total=total)))
        self.drawString(2 * cm, 1.1 * cm, winansi(m["disclaimer"]))


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return dict(
        h1=ParagraphStyle("h1", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20, leading=24, alignment=0, textColor=BRAND),
        h2=ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=13, leading=16, spaceBefore=14, spaceAfter=6, keepWithNext=1),
        body=ParagraphStyle("body", parent=base["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13),
        small=ParagraphStyle("small", parent=base["BodyText"], fontName="Helvetica", fontSize=8.5, leading=11, textColor=GREY),
        cell=ParagraphStyle("cell", parent=base["BodyText"], fontName="Helvetica", fontSize=9, leading=11),
        cellb=ParagraphStyle("cellb", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=9, leading=11),
    )


def _table(rows: list[list[object]], widths: list[float], st: dict[str, ParagraphStyle], header: bool = True) -> Table:
    data = [[_p(c, st["cellb"] if header and i == 0 else st["cell"]) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, LIGHT),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")))
    t.setStyle(TableStyle(style))
    return t


def _bar_chart(points: list[list], width: float, height: float, title: str, lang: str, color=BRAND) -> Drawing:
    d = Drawing(width, height)
    d.add(String(0, height - 10, winansi(title), fontName="Helvetica-Bold", fontSize=9, fillColor=GREY))
    if not points:
        d.add(String(0, height / 2, winansi(tr(lang, "chart.nodata")), fontName="Helvetica", fontSize=9, fillColor=GREY))
        return d
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 38, 22, width - 48, height - 42
    by_day = {date.fromisoformat(p[0]): p[1] for p in points}
    first, last = min(by_day), max(by_day)
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    chart.data = [[by_day.get(d) for d in days]]  # Tage ohne Messung bleiben leer (None), nie 0
    chart.bars[0].fillColor = color
    chart.bars.strokeColor = None
    step = max(1, len(days) // 14)
    chart.categoryAxis.categoryNames = [d.strftime("%d.%m.") if i % step == 0 else "" for i, d in enumerate(days)]
    chart.categoryAxis.labels.fontSize = 6
    chart.categoryAxis.labels.angle = 45
    chart.categoryAxis.labels.dy = -6
    chart.categoryAxis.labels.boxAnchor = "e"
    chart.valueAxis.valueMin = 0
    chart.valueAxis.labels.fontSize = 6
    chart.valueAxis.labelTextFormat = lambda v: fmt_num(v, 0)
    d.add(chart)
    return d


def _line_chart(points: list[list], width: float, height: float, title: str, lang: str, color=BRAND) -> Drawing:
    d = Drawing(width, height)
    d.add(String(0, height - 10, winansi(title), fontName="Helvetica-Bold", fontSize=9, fillColor=GREY))
    if not points:
        d.add(String(0, height / 2, winansi(tr(lang, "chart.nodata")), fontName="Helvetica", fontSize=9, fillColor=GREY))
        return d
    base = date.fromisoformat(points[0][0])
    pts = [((date.fromisoformat(p[0]) - base).days, p[1]) for p in points]  # nur vorhandene Tage, Lücken bleiben Lücken
    lp = LinePlot()
    lp.x, lp.y, lp.width, lp.height = 38, 22, width - 48, height - 42
    lp.data = [pts]
    lp.lines[0].strokeColor = color
    lp.lines[0].strokeWidth = 1.4
    lp.lines[0].symbol = None
    vals = [v for _, v in pts]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.15 or max(abs(hi) * 0.05, 1)
    lp.yValueAxis.valueMin, lp.yValueAxis.valueMax = lo - pad, hi + pad
    lp.yValueAxis.labels.fontSize = 6
    lp.yValueAxis.labelTextFormat = lambda v: fmt_num(v, 1)
    lp.xValueAxis.valueMin = 0
    lp.xValueAxis.valueMax = max(pts[-1][0], 1)
    lp.xValueAxis.labels.fontSize = 6
    lp.xValueAxis.labelTextFormat = lambda v, b=base: fmt_date(date.fromordinal(b.toordinal() + int(round(v))))[:6]
    d.add(lp)
    return d


def _metric_rows(data: dict, lang: str) -> list[list[str]]:
    m = data["metrics"]
    t = lambda k: tr(lang, k)  # noqa: E731
    rows = [[t("col.metric"), t("col.value"), t("col.days"), t("col.missing")]]

    def add(label: str, value: str, block: dict) -> None:
        rows.append([label, value, f'{block["days_with_data"]} / {block["period_days"]}', str(block["missing_days"])])

    s, e, r, h, w, sl = m["steps"], m["active_energy"], m["resting_hr"], m["hrv"], m["weight"], m["sleep"]
    add(t("sum.steps_total"), fmt_num(s["total"], 0), s)
    add(t("sum.steps_avg"), fmt_num(s["avg_per_day"], 0), s)
    add(t("sum.energy_total"), f'{fmt_num(e["total"], 0)} kcal', e)
    add(t("sum.energy_avg"), f'{fmt_num(e["avg_per_day"], 0)} kcal', e)
    add(t("sum.rhr"), f'{fmt_num(r["mean"], 1)} {t("u.bpm")}', r)
    add(t("sum.hrv"), f'{fmt_num(h["mean"], 1)} ms', h)
    add(t("sum.weight_last"), f'{fmt_num(w["last"], 1)} kg', w)
    add(t("sum.weight_change"), f'{fmt_num(w["change"], 1)} kg' if w["change"] is not None else "–", w)
    add(t("sum.sleep_avg"), fmt_hours(sl["avg_asleep_h"]), sl)
    add(t("sum.sleep_eff"), f'{fmt_num(sl["avg_efficiency"], 0)} %' if sl["avg_efficiency"] is not None else "–", sl)
    add(t("sum.sleep_reg"), fmt_num(sl["regularity"], 0), sl)
    return rows


def render_pdf(report, user, lang: str | None = None) -> bytes:
    lang = lang or lang_of(user)
    tz = tz_of(user)
    data = report.data
    t = lambda k, **kw: tr(lang, k, **kw)  # noqa: E731
    st = _styles()
    ps, pe = date.fromisoformat(data["period"]["start"]), date.fromisoformat(data["period"]["end"])
    period = f"{fmt_date(ps)} – {fmt_date(pe)}"
    asof = fmt_dt(report.data_as_of, tz) if report.data_as_of else t("asof.none")
    _NumberedCanvas.meta = dict(
        app=t("app"), title=report.title, page=t("footer.page"), disclaimer=t("disclaimer"),
        footer_line=f'{t("footer.period")}: {period}  |  {t("footer.user")}: {user.display_name}  |  {t("footer.asof")}: {asof}',
    )
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2.1 * cm, bottomMargin=2.4 * cm,
                            title=winansi(report.title), author=winansi(t("app")), pageCompression=0)
    W = A4[0] - 4 * cm
    flow: list = [_p(report.title, st["h1"]), Spacer(1, 4)]
    flow.append(_p(f'{t("footer.period")}: {period}', st["body"]))
    flow.append(_p(f'{t("footer.user")}: {user.display_name}', st["body"]))
    flow.append(_p(f'{t("footer.asof")}: {asof}', st["body"]))
    if data.get("sources"):  # ältere Berichte haben die Angabe nicht
        flow.append(_p(f'{t("footer.sources")}: {source_names(data["sources"])}', st["body"]))
    flow.append(_p(t("generated", when=fmt_dt(report.created_at, tz)), st["small"]))
    flow.append(Spacer(1, 6))
    flow.append(_p(t("disclaimer"), st["small"]))

    flow.append(_p(t("section.summary"), st["h2"]))
    flow.append(_table(_metric_rows(data, lang), [W * 0.45, W * 0.23, W * 0.16, W * 0.16], st))

    flow.append(_p(t("section.trends"), st["h2"]))
    rows = [[t("col.metric"), t("col.value"), t("col.previous"), t("col.change")]]
    for tr_ in data["trends"]:
        unit = t(tr_["unit"]) if tr_["unit"] else ""
        digits = 0 if tr_["metric"] in ("steps", "active_energy", "workouts") else 1
        cur = f'{fmt_num(tr_["current"], digits)} {unit}'.strip() if tr_["current"] is not None else "–"
        prev = f'{fmt_num(tr_["previous"], digits)} {unit}'.strip() if tr_["previous"] is not None else "–"
        if tr_["change_pct"] is None:
            chg = "–"
        else:
            sign = "+" if tr_["change_pct"] > 0 else ""
            chg = f'{sign}{fmt_num(tr_["change_pct"], 1)} % ({t("dir." + tr_["direction"])})'
        rows.append([t("m." + tr_["metric"]), cur, prev, chg])
    flow.append(_table(rows, [W * 0.28, W * 0.22, W * 0.22, W * 0.28], st))
    if any(x["change_pct"] is None for x in data["trends"]):
        flow.append(_p(t("trend.none"), st["small"]))

    flow.append(_p(t("section.workouts"), st["h2"]))
    wk = data["metrics"]["workouts"]
    if not wk["by_sport"]:
        flow.append(_p(t("workouts.none"), st["body"]))
    else:
        rows = [[t("col.sport"), t("col.count"), t("col.distance"), t("col.duration"), t("col.energy")]]
        for s in [dict(x, label=sport_label(lang, x["activity"])) for x in wk["by_sport"]] + [dict(wk["total"], label=t("sum.workouts"))]:
            rows.append([s["label"], str(s["count"]), f'{fmt_num(s["distance_km"], 1)} km', f'{fmt_num(s["duration_min"], 0)} min',
                         f'{fmt_num(s["energy_kcal"], 0)} kcal'])
        flow.append(_table(rows, [W * 0.28, W * 0.12, W * 0.2, W * 0.2, W * 0.2], st))

    flow.append(_p(t("section.rings"), st["h2"]))
    rg = data["metrics"]["rings"]
    if rg["days_with_data"] == 0:
        flow.append(_p(t("rings.none"), st["body"]))
    else:
        n = rg["days_with_data"]
        rows = [[t("col.metric"), t("col.value")]] + [
            [t(k), t("n.of", a=rg[f], b=n)] for k, f in (("sum.rings_all", "all_days"), ("sum.rings_move", "move_days"),
                                                          ("sum.rings_exercise", "exercise_days"), ("sum.rings_stand", "stand_days"))]
        flow.append(_table(rows, [W * 0.6, W * 0.4], st))

    flow.append(_p(t("section.missing"), st["h2"]))
    if not data["missing"]:
        flow.append(_p(t("missing.none"), st["body"]))
    for mm in data["missing"]:
        key = "missing.nodata" if mm["no_data"] else "missing.line"
        flow.append(_p("• " + t(key, metric=t("m." + mm["metric"]), missing=mm["missing_days"], total=mm["period_days"]), st["body"]))

    flow.append(_p(t("section.charts"), st["h2"]))
    m = data["metrics"]
    ch_w, ch_h = W, 150
    flow.append(KeepTogether([_bar_chart(m["steps"]["daily"], ch_w, ch_h, t("chart.steps"), lang), Spacer(1, 8)]))
    flow.append(KeepTogether([_line_chart(m["resting_hr"]["daily"], ch_w, ch_h, t("chart.resting_hr") + " (" + t("u.bpm") + ")", lang), Spacer(1, 8)]))
    flow.append(KeepTogether([_line_chart(m["weight"]["daily"], ch_w, ch_h, t("chart.weight") + " (kg)", lang), Spacer(1, 8)]))
    flow.append(KeepTogether([_line_chart(m["sleep"]["daily"], ch_w, ch_h, t("chart.sleep"), lang), Spacer(1, 8)]))

    if report.ai_comment:
        flow.append(_p(t("section.ai"), st["h2"]))
        for para in report.ai_comment.split("\n\n"):
            flow.append(_p(para.strip(), st["body"]))
            flow.append(Spacer(1, 4))
        flow.append(_p(t("ai.note"), st["small"]))

    doc.build(flow, canvasmaker=_NumberedCanvas)
    return buf.getvalue()
