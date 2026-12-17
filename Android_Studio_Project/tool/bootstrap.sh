#!/usr/bin/env bash
# One-time setup: generates the Android (and iOS) platform folders for YOUR Flutter version, then applies the
# small manifest changes Factory Tantra needs. Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v flutter >/dev/null || { echo "Flutter not found on PATH. See the Installation Guide."; exit 1; }
[[ -d android ]] || flutter create --platforms=android --org com.factorytantra --project-name factory_tantra .
MANIFEST=android/app/src/main/AndroidManifest.xml
if ! grep -q 'android.permission.INTERNET' "$MANIFEST"; then
  sed -i 's#<application#<uses-permission android:name="android.permission.INTERNET"/>\n    <application#' "$MANIFEST"
fi
# Factory LAN servers usually speak plain http://. Remove this line once you serve the API over HTTPS.
grep -q usesCleartextTraffic "$MANIFEST" || sed -i 's#<application#<application android:usesCleartextTraffic="true"#' "$MANIFEST"
sed -i 's#android:label="[^"]*"#android:label="Factory Tantra"#' "$MANIFEST"
flutter pub get
echo "Done. Next: flutter analyze && flutter test, then flutter run (phone connected)."
