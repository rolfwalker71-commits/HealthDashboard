#!/usr/bin/env python3
"""Füllt einen lokal laufenden Server mit SYNTHETISCHEN Demodaten (keine echten Gesundheitsdaten).
Aufruf: python3 scripts/seed_demo.py http://localhost:8000 admin@example.com <passwort>"""
import math
import random
import sys
import uuid
from datetime import UTC, datetime, timedelta

import httpx

base, email, pw = sys.argv[1], sys.argv[2], sys.argv[3]
random.seed(42)
c = httpx.Client(base_url=f"{base}/api/v1", timeout=60)
tok = c.post("/auth/login", json={"email": email, "password": pw, "device": {"name": "iPhone (Demo)", "platform": "ios", "model": "iPhone17,1", "app_version": "1.0"}}).json()
H = {"Authorization": f"Bearer {tok['access_token']}"}
dev = tok["device_id"]
HK = "HKQuantityTypeIdentifier"
today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def post(path, body):
    r = c.post(path, headers=H, json=body)
    if r.status_code >= 400:
        raise SystemExit(f"{path}: {r.status_code} {r.text[:300]}")


def samples(type_, rows, unit):
    for i in range(0, len(rows), 2000):
        post("/sync/batches", {"batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": type_, "anchor": None, "history_complete": True,
             "samples": [{"hk_uuid": str(uuid.uuid4()), "start": s.isoformat(), "end": e.isoformat(), "value": v, "unit": unit, "source_name": "Apple Watch"} for s, e, v in rows[i:i + 2000]]})


days = 150
steps, hr, rhr, hrv, mass, energy, vo2 = [], [], [], [], [], [], []
for d in range(days, 0, -1):
    day = today - timedelta(days=d)
    wk = day.weekday() >= 5
    n = int(random.gauss(8500 if not wk else 11000, 2200))
    for h, share in ((8, .2), (12, .25), (17, .35), (20, .2)):
        steps.append((day + timedelta(hours=h), day + timedelta(hours=h, minutes=30), max(300, n * share * random.uniform(.85, 1.15))))
    energy.append((day + timedelta(hours=18), day + timedelta(hours=19), max(150, n * .045 + random.gauss(0, 40))))
    rhr.append((day + timedelta(hours=7), day + timedelta(hours=7, minutes=1), 58 - (days - d) * 0.025 + random.gauss(0, 1.5)))
    hrv.append((day + timedelta(hours=4), day + timedelta(hours=4, minutes=1), 48 + (days - d) * 0.06 + random.gauss(0, 6)))
    for h in range(9, 21, 3):
        hr.append((day + timedelta(hours=h), day + timedelta(hours=h, minutes=1), random.gauss(78, 9)))
    if d % 3 == 0:
        mass.append((day + timedelta(hours=7, minutes=10), day + timedelta(hours=7, minutes=10), 82.5 - (days - d) * 0.03 + random.gauss(0, .3)))
vo2.append((today - timedelta(days=30), today - timedelta(days=30), 44.2))
samples(f"{HK}StepCount", steps, "count"); samples(f"{HK}ActiveEnergyBurned", energy, "kcal")
samples(f"{HK}RestingHeartRate", rhr, "count/min"); samples(f"{HK}HeartRateVariabilitySDNN", hrv, "ms")
samples(f"{HK}HeartRate", hr, "count/min"); samples(f"{HK}BodyMass", mass, "kg"); samples(f"{HK}VO2Max", vo2, "mL/kg/min")

# Schlaf (Watch mit Phasen), HRV hängt leicht von der Schlafdauer ab
sleep = []
for d in range(days, 0, -1):
    wake = today - timedelta(days=d) + timedelta(hours=6, minutes=random.randint(30, 75))
    total = timedelta(hours=random.uniform(5.8, 8.4))
    start = wake - total - timedelta(minutes=random.randint(5, 20))
    t = start
    plan = [(3, .35), (4, .18), (3, .17), (5, .2), (2, .02), (3, .08)]
    for stage, share in plan:
        end = min(t + total * share, wake)
        sleep.append((t, end, stage)); t = end
for i in range(0, len(sleep), 2000):
    post("/sync/batches", {"batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": "HKCategoryTypeIdentifierSleepAnalysis", "anchor": None, "history_complete": True,
         "samples": [{"hk_uuid": str(uuid.uuid4()), "start": s.isoformat(), "end": e.isoformat(), "category_value": v, "source_name": "Apple Watch"} for s, e, v in sleep[i:i + 2000]]})

# Aktivitätsringe
post("/sync/activity-summaries", {"batch_id": str(uuid.uuid4()), "device_id": dev, "anchor": None, "history_complete": True, "summaries": [
    {"day": (today - timedelta(days=d)).date().isoformat(), "active_energy_kcal": random.uniform(280, 720), "active_energy_goal": 500, "exercise_min": random.uniform(10, 60), "exercise_goal": 30,
     "stand_hours": random.randint(7, 13), "stand_goal": 12} for d in range(days, 0, -1)]})

# Workouts mit Route (Kreisrunde am Zürichsee-Ufer, synthetisch) und Puls
def route(n, lat0, lon0, km):
    r = km / (2 * math.pi) / 111.195
    return [(lat0 + r * math.sin(2 * math.pi * i / n), lon0 + r * math.cos(2 * math.pi * i / n) / math.cos(math.radians(lat0)) - r / math.cos(math.radians(lat0)), 410 + 18 * math.sin(4 * math.pi * i / n) + random.gauss(0, .6)) for i in range(n)]


for d, sport, km, minutes in ((3, "running", 8.4, 46), (6, "cycling", 31.0, 82), (9, "running", 5.2, 29), (12, "hiking", 12.5, 190), (16, "running", 10.1, 55), (20, "cycling", 45.0, 120), (24, "running", 8.1, 45)):
    start = today - timedelta(days=d) + timedelta(hours=17, minutes=random.randint(0, 40))
    end = start + timedelta(minutes=minutes)
    hk = str(uuid.uuid4())
    post("/sync/workouts", {"batch_id": str(uuid.uuid4()), "device_id": dev, "anchor": None, "history_complete": True, "deleted_uuids": [], "workouts": [{
        "hk_uuid": hk, "activity_type": 37, "activity_name": sport, "start": start.isoformat(), "end": end.isoformat(), "duration_s": minutes * 60, "distance_m": km * 1000,
        "energy_kcal": km * (62 if sport == "running" else 28), "elevation_gain_m": 70, "avg_hr": 148, "max_hr": 176, "indoor": False, "source_name": "Apple Watch", "statistics": []}]})
    hrs = [(start + timedelta(seconds=s), start + timedelta(seconds=s + 5), 120 + 55 * math.sin(math.pi * s / (minutes * 60)) + random.gauss(0, 4)) for s in range(0, minutes * 60, 15)]
    samples(f"{HK}HeartRate", hrs, "count/min")
    pts = route(min(1800, minutes * 20), 47.3769, 8.5417, km)
    for off in range(0, len(pts), 2000):
        post(f"/sync/workouts/{hk}/route", {"device_id": dev, "offset": off, "points": [
            {"t": (start + timedelta(seconds=(off + i) * minutes * 60 / len(pts))).isoformat(), "lat": la, "lon": lo, "alt": al, "h_acc": 5} for i, (la, lo, al) in enumerate(pts[off:off + 2000])]})
print("Demodaten eingespielt:", len(steps), "Schrittwerte,", len(sleep), "Schlafintervalle")
