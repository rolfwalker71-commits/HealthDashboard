import csv
import io
import json
from datetime import UTC, date, datetime, timedelta

from .helpers_reports import STEPS, WEIGHT, pdf_pages, pdf_text, seed_daily, seed_rings, seed_sleep, seed_sync, seed_workouts, user_headers

API = "/api/v1/reports"
D = lambda d: date(2026, 9, 28) + timedelta(days=d)  # noqa: E731


async def make_report(client, h, u, lang_extra=None):
    await seed_daily(u.id, STEPS, {D(0): 1000, D(1): 2000, D(4): 4000})
    await seed_daily(u.id, WEIGHT, {D(0): 80.0, D(6): 79.5})
    await seed_sleep(u.id, {D(1): 7.0, D(2): 8.0, D(3): 6.5})
    await seed_workouts(u.id, [(D(1), "running", 10, 50, 600)])
    await seed_rings(u.id, [(D(0), 600, 35, 12)])
    await seed_sync(u.id, datetime(2026, 10, 4, 21, 15, tzinfo=UTC))
    r = await client.post(API, headers=h, json={"kind": "custom", "start": "2026-09-28", "end": "2026-10-04"})
    assert r.status_code == 201, r.text
    return r.json()


async def test_pdf_is_valid_and_contains_header_data(client):
    u, h = await user_headers(client)
    rep = await make_report(client, h, u)
    r = await client.get(f"{API}/{rep['id']}/pdf", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert "bericht-2026-09-28_2026-10-04.pdf" in r.headers["content-disposition"]
    pdf = r.content
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF") and len(pdf) > 5000
    pages = pdf_pages(pdf)
    assert pages >= 2
    text = pdf_text(pdf)
    assert "Bericht 28.09.2026 – 04.10.2026" in text  # Titel mit Zeitraum
    assert "Zeitraum: 28.09.2026 – 04.10.2026" in text
    assert "Benutzer: a" in text
    assert "Datenstand: 04.10.2026 23:15" in text  # 21:15 UTC = 23:15 in Zürich (Sommerzeit)
    assert f"Seite 1 von {pages}" in text and f"Seite {pages} von {pages}" in text
    assert "keine medizinische Beurteilung" in text
    assert "Hinweise auf fehlende Daten" in text and "an 4 von 7 Tagen ohne Messung" in text  # Schritte: 3 Messtage
    assert "7 h 10 min" in text  # Schlaf Ø (7 + 8 + 6.5) / 3
    assert "Laufen" in text


async def test_pdf_english_and_exotic_characters(client):
    u, h = await user_headers(client, locale="en")
    rep = await make_report(client, h, u)
    from health_api.db import session_maker
    from health_api.models import User
    async with session_maker()() as db:
        row = await db.get(User, u.id)
        row.display_name = "Zoë ✓ 日本"
        await db.commit()
    r = await client.get(f"{API}/{rep['id']}/pdf", headers=h)
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    text = pdf_text(r.content)
    assert "Period: 28.09.2026 – 04.10.2026" in text and "Data as of: 04.10.2026 23:15" in text
    assert "not a medical assessment" in text
    assert "Benutzer: " not in text and "User: Zoë" in text  # nicht darstellbare Zeichen werden ersetzt, kein Absturz
    assert "Page 1 of" in text


async def test_pdf_with_ai_comment(client, monkeypatch):
    import sys
    import types
    u, h = await user_headers(client)

    async def fake(db, user, data, lang):
        assert "user" not in data and lang == "de"
        return "Ein neutraler Kommentar.\n\nZweiter Absatz."
    mod = types.ModuleType("health_api.ai.report_comment")
    mod.generate_report_comment = fake
    monkeypatch.setitem(sys.modules, "health_api.ai.report_comment", mod)
    rep = (await client.post(API, headers=h, json={"kind": "custom", "start": "2026-09-28", "end": "2026-10-04", "include_ai": True})).json()
    assert rep["has_ai_comment"] is True and rep["ai_comment"].startswith("Ein neutraler")
    text = pdf_text((await client.get(f"{API}/{rep['id']}/pdf", headers=h)).content)
    assert "KI-Kommentar" in text and "Zweiter Absatz." in text


async def test_ai_comment_failures_are_ignored(client, monkeypatch):
    import sys
    import types
    _, h = await user_headers(client)
    for fn in (None, "boom"):
        mod = types.ModuleType("health_api.ai.report_comment")

        async def f(db, user, data, lang, _m=fn):
            if _m == "boom":
                raise RuntimeError("Anbieter nicht erreichbar")
            return None
        mod.generate_report_comment = f
        monkeypatch.setitem(sys.modules, "health_api.ai.report_comment", mod)
        r = await client.post(API, headers=h, json={"kind": "custom", "start": "2026-09-28", "end": "2026-10-04", "include_ai": True})
        assert r.status_code == 201 and r.json()["ai_comment"] is None
    monkeypatch.setitem(sys.modules, "health_api.ai.report_comment", None)  # Import schlägt fehl (ImportError)
    r = await client.post(API, headers=h, json={"kind": "custom", "start": "2026-09-28", "end": "2026-10-04", "include_ai": True})
    assert r.status_code == 201 and r.json()["ai_comment"] is None


async def test_csv_format(client):
    u, h = await user_headers(client)
    rep = await make_report(client, h, u)
    r = await client.get(f"{API}/{rep['id']}/csv", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.content.startswith(b"\xef\xbb\xbf")  # UTF-8 mit BOM
    text = r.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    assert rows[0] == ["Bericht", "Bericht 28.09.2026 – 04.10.2026"]
    assert ["Zeitraum", "28.09.2026 - 04.10.2026"] in rows and ["Datenstand", "04.10.2026 23:15"] in rows
    total = next(x for x in rows if x and x[0] == "Schritte gesamt")
    assert total[1] == "7000" and total[3] == "3" and total[4] == "4"
    i = next(k for k, x in enumerate(rows) if x and x[0] == "Datum")
    header, daily = rows[i], rows[i + 1:]
    assert "Schritte" in header and "Gewicht" in header
    by = {x[0]: dict(zip(header, x, strict=False)) for x in daily}
    assert by["28.09.2026"]["Schritte"] == "1000" and by["29.09.2026"]["Schritte"] == "2000"
    assert by["30.09.2026"]["Schritte"] == "" and by["01.10.2026"]["Schritte"] == ""  # Tage ohne Messung bleiben leer, nie 0
    assert by["02.10.2026"]["Schritte"] == "4000"
    assert all(len(x[0]) == 10 and x[0][2] == "." for x in daily if x)


async def test_json_export(client):
    u, h = await user_headers(client)
    rep = await make_report(client, h, u)
    r = await client.get(f"{API}/{rep['id']}/json", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    j = json.loads(r.content)
    assert j["id"] == rep["id"] and j["period_start"] == "2026-09-28" and j["data"]["metrics"]["steps"]["total"] == 7000
    assert j["data"]["version"] == 1
