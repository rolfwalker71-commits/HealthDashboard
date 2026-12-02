#!/bin/sh
# Baut die signierte APK, prüft und veröffentlicht sie samt icon.png als GitHub-Release.
# Vorher versionCode (yyyymmddNN) und versionName in app/build.gradle.kts erhöhen, committen und pushen.
#   sh scripts/release.sh ["Notizen"]
# Das Tag beginnt bewusst NICHT mit «v»: v*-Tags gehören den Server-Releases (Docker-Images).
set -e
cd "$(dirname "$0")/.."
export JAVA_HOME="${JAVA_HOME:-$(/usr/libexec/java_home -v 21)}"
[ -f keystore.properties ] || { echo "keystore.properties fehlt (Signierschlüssel)"; exit 1; }
[ -z "$(git status --porcelain)" ] || { echo "Arbeitsverzeichnis nicht sauber"; exit 1; }

./gradlew --console=plain -q testDebugUnitTest assembleRelease

NAME=$(sed -n 's/.*versionName = "\(.*\)".*/\1/p' app/build.gradle.kts)
CODE=$(sed -n 's/.*versionCode = \([0-9]*\).*/\1/p' app/build.gradle.kts)
TAG="android-$NAME-$CODE"
OUT="$(mktemp -d)"
cp app/build/outputs/apk/release/app-release.apk "$OUT/HealthSync-$NAME-$CODE.apk"
cp ../web/public/icon-512.png "$OUT/icon.png"
gh release create "$TAG" "$OUT/HealthSync-$NAME-$CODE.apk" "$OUT/icon.png" --target "$(git rev-parse HEAD)" \
  --title "Health Sync für Android $NAME ($CODE)" \
  --notes "${1:-Installation: APK auf dem Android-Gerät herunterladen und öffnen (Android 9 oder neuer mit Health Connect).}"
echo "Release $TAG veröffentlicht."
