#!/usr/bin/env bash
# One-time setup: generates the Android (and iOS) platform folders for YOUR Flutter version, then applies the
# small manifest changes Factory Tantra needs. Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v flutter >/dev/null || { echo "Flutter not found on PATH. See the Installation Guide."; exit 1; }
[[ -d android ]] || flutter create --platforms=android --org com.factorytantra --project-name factory_tantra .
MANIFEST=android/app/src/main/AndroidManifest.xml
if ! grep -q 'android.permission.INTERNET' "$MANIFEST"; then
  sed -i.bak 's#<application#<uses-permission android:name="android.permission.INTERNET"/>\n    <application#' "$MANIFEST"
fi
# QR scanning needs the camera (optional hardware: the app still installs on phones without one)
if ! grep -q 'android.permission.CAMERA' "$MANIFEST"; then
  sed -i.bak 's#<application#<uses-permission android:name="android.permission.CAMERA"/>\n    <uses-feature android:name="android.hardware.camera" android:required="false"/>\n    <application#' "$MANIFEST"
fi
# Factory LAN servers usually speak plain http://. Remove this line once you serve the API over HTTPS.
grep -q usesCleartextTraffic "$MANIFEST" || sed -i.bak 's#<application#<application android:usesCleartextTraffic="true"#' "$MANIFEST"
sed -i.bak 's#android:label="[^"]*"#android:label="Factory Tantra"#' "$MANIFEST"
# Flutter's template test refers to a MyApp class that does not exist here
if [[ -f test/widget_test.dart ]] && grep -q MyApp test/widget_test.dart; then rm test/widget_test.dart; fi
rm -f android/app/src/main/AndroidManifest.xml.bak   # (sed -i.bak works on both Linux and macOS)
flutter pub get
echo "Done. Next: flutter analyze && flutter test, then flutter run (phone connected)."
