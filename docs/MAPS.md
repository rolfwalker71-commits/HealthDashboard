# Karten für GPS-Routen

Die Web-App zeigt Workout-Routen auf einer Karte. Es gibt zwei Anbieter; die App wählt automatisch:

1. **Apple Karten (MapKit JS)** – wird verwendet, sobald ein MapKit-JS-Schlüssel eingerichtet ist.
2. **OpenStreetMap-Kacheln (MapLibre)** – Standard ohne Einrichtung und automatischer Rückfall, falls Apple Karten nicht lädt.

**Datenschutz:** Der Kartenanbieter sieht den angezeigten Kartenausschnitt (nicht die Route selbst). Ohne Einrichtung wird nichts von Apple geladen. Wer das vermeiden will, setzt `HEALTH_MAP_TILE_URL=` (leer): dann wird die Strecke ohne Hintergrundkarte gezeichnet, oder trägt einen eigenen Tile-Server ein.

## Apple Karten einrichten (kostenlos im Rahmen des Apple Developer Program)

Im Apple-Developer-Konto (https://developer.apple.com/account):

1. *Certificates, Identifiers & Profiles → Identifiers → +* → **Maps IDs** → anlegen (z. B. `maps.ch.rolfwalker.health`).
2. *Keys → +* → Name vergeben, **MapKit JS** ankreuzen, die Maps ID zuordnen, speichern und die **`.p8`-Datei laden** (nur einmal möglich). Die angezeigte **Key ID** notieren.
3. Die **Team ID** steht oben rechts im Konto (für dieses Projekt `9XZWUZ7Z26`).

Auf dem Server in der `.env`:

```
HEALTH_MAPKIT_TEAM_ID=9XZWUZ7Z26
HEALTH_MAPKIT_KEY_ID=<Key ID>
# Inhalt der .p8-Datei als eine Zeile, Zeilenumbrüche als \n:
HEALTH_MAPKIT_PRIVATE_KEY=-----BEGIN PRIVATE KEY-----\nMIGT...\n-----END PRIVATE KEY-----
# Empfohlen: nur diese Adresse darf das Token verwenden
HEALTH_MAPKIT_ORIGIN=https://health.example.ch
```

Danach `scripts/deploy.sh`. Die API stellt dann kurzlebige Tokens (30 Minuten) aus; der private Schlüssel verlässt den Server nie. Kontrolle: `GET /api/v1/config` meldet `"provider": "apple"`.

## Verhalten und Grenzen

- Schlägt das Laden von MapKit JS oder das Token fehl, zeigt die Seite automatisch die OpenStreetMap-Karte.
- Der Rückfall und die Anbindung sind automatisiert getestet (MapKit JS durch einen Platzhalter ersetzt). **Nicht getestet** ist die Darstellung mit echten Apple-Kacheln, weil dafür ein echter Schlüssel nötig ist.
- Die Content-Security-Policy erlaubt das Skript von `https://cdn.apple-mapkit.com` (`infrastructure/nginx/web.conf`).

## OpenStreetMap-Kacheln zeigen «Access blocked» (403)

Die öffentlichen OSM-Server verlangen einen `Referer` und blockieren Anfragen ohne. Der Web-Container sendet deshalb
`Referrer-Policy: strict-origin-when-cross-origin` (nur die eigene Domain, kein Pfad). Wird ein anderer Proxy davor gesetzt, darf er
`no-referrer` nicht erzwingen. Für dauerhaften Betrieb mit vielen Aufrufen gilt die OSM-Nutzungsrichtlinie: eigenen Tile-Server oder
einen Anbieter eintragen (`HEALTH_MAP_TILE_URL`), oder Apple Karten verwenden.
