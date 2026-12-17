#!/usr/bin/env bash
# CI preparation (Codemagic): generate android/ and ios/ for the CI's Flutter version, apply the project settings, fetch packages.
set -euo pipefail
cd "$(dirname "$0")/.."
BUNDLE_ID="${BUNDLE_ID:-com.factorytantra.app}"
IOS_MIN="${IOS_MIN:-15.5}"
[[ -d android && -d ios ]] || flutter create --platforms=android,ios --org com.factorytantra --project-name factory_tantra .
python3 tool/ci_patch.py "$BUNDLE_ID" "$IOS_MIN" "${ALLOW_HTTP_ANY:-false}"
flutter pub get
