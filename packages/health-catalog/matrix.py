#!/usr/bin/env python3
"""Erzeugt docs/HEALTHKIT_COMPATIBILITY.md aus dem Katalog (Kompatibilitäts- und Berechtigungsmatrix)."""
import json
import pathlib
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]
cat = json.loads((ROOT / "packages/health-catalog/catalog.json").read_text())
types = cat["types"]
c = Counter(t["sync"] for t in types)
MODE = {
    "sync": "Wird als Einzelmesswert importiert und synchronisiert.",
    "adapter": "Wird über einen spezialisierten Adapter importiert (eigener Datenaufbau).",
    "unsupported": "In Version 1 nicht unterstützt. Bleibt in Apple Health; wird nicht angefragt oder übertragen.",
    "local_only": "Klinische Daten: bleiben ausschliesslich lokal auf dem Gerät. Nicht angefragt, nicht übertragen, nie an KI.",
}
out = [
    "# HealthKit-Kompatibilitäts- und Berechtigungsmatrix", "",
    f"Katalogversion {cat['version']} · {len(types)} Datentypen. Erzeugt mit `python3 packages/health-catalog/matrix.py` aus `packages/health-catalog/catalog.json`; nicht von Hand ändern.", "",
    "Die Identifikatoren sind die rohen HealthKit-Konstanten. Die App löst sie zur Laufzeit auf; ist ein Typ im installierten SDK oder auf dem Gerät nicht vorhanden, wird er als «nicht verfügbar» ausgewiesen. Es werden keine Typen erfunden.", "",
    "HealthKit verrät einen verweigerten *Lesezugriff* nicht. Die App behauptet deshalb nie einen Berechtigungsstatus, sondern zeigt nur «Anfrage gestellt» und «Daten gefunden».", "",
    "## Übertragungsart", "", "| Art | Anzahl | Bedeutung |", "|---|---|---|",
]
for k in ("sync", "adapter", "unsupported", "local_only"):
    out.append(f"| `{k}` | {c.get(k, 0)} | {MODE[k]} |")
out += ["", "## Besonders sensible Daten", "",
        "Als `sensitive` markiert sind Zyklus/Fortpflanzung, Symptome, klinische Daten, Achtsamkeit, GPS-Routen und EKG. Sie werden nie automatisch mit der Familie geteilt und nie ungeprüft an externe KI-Dienste gesendet.", ""]
by = defaultdict(list)
for t in types:
    by[t["sync"]].append(t)
for k in ("adapter", "unsupported", "local_only"):
    out += [f"## Typen mit Art `{k}`", "", "| Typ | Name (de) | Hinweis |", "|---|---|---|"]
    for t in by[k]:
        out.append(f"| `{t['id']}` | {t['name']['de']} | {t.get('note', '')} |")
    out.append("")
out += ["## Typen mit Art `sync` nach Gruppe", "", "| Gruppe | Anzahl | sensibel |", "|---|---|---|"]
g = defaultdict(lambda: [0, 0])
for t in by["sync"]:
    g[t["group"]][0] += 1
    g[t["group"]][1] += int(t["sensitive"])
for k, (n, s) in sorted(g.items()):
    out.append(f"| {k} | {n} | {'ja' if s else 'nein'} |")
out.append("")
out += ["## Android (Health Connect)", "", "Diese Typen liefert auch bzw. nur die Android-App; alle übrigen gibt es nur auf Apple.", "", "| Typ | Name (de) | nur Android |", "|---|---|---|"]
for t in types:
    if "health_connect" in t["platforms"]:
        out.append(f"| `{t['id']}` | {t['name']['de']} | {'ja' if 'apple_health' not in t['platforms'] else ''} |")
out.append("")
(ROOT / "docs/HEALTHKIT_COMPATIBILITY.md").write_text("\n".join(out))
print("geschrieben:", dict(c))
