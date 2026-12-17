#!/usr/bin/env python3
"""Portable project preparation for CI (Codemagic) - the same edits tool/bootstrap makes, plus the iOS settings.
Usage: python3 tool/ci_patch.py <bundle_id> <ios_min_version> [allow_http_any]
Works on macOS and Linux (no GNU-only sed). Prints every change; fails loudly if a required edit could not be made."""
import plistlib
import re
import sys
from pathlib import Path

bundle_id = sys.argv[1] if len(sys.argv) > 1 else "com.factorytantra.app"
ios_min = sys.argv[2] if len(sys.argv) > 2 else "15.5"
allow_http_any = (sys.argv[3].lower() == "true") if len(sys.argv) > 3 else False
problems = []


def edit(path: Path, fn, required=True):
    if not path.exists():
        if required:
            problems.append(f"missing {path}")
        return
    old = path.read_text()
    new = fn(old)
    if new != old:
        path.write_text(new)
        print(f"patched {path}")
    else:
        print(f"unchanged {path}")


# ------------------------------------------------------------------ Android (mirrors tool/bootstrap.*)
def android(s: str) -> str:
    if "android.permission.INTERNET" not in s:
        s = s.replace("<application", '<uses-permission android:name="android.permission.INTERNET"/>\n    <application', 1)
    if "android.permission.CAMERA" not in s:
        s = s.replace("<application", '<uses-permission android:name="android.permission.CAMERA"/>\n    '
                      '<uses-feature android:name="android.hardware.camera" android:required="false"/>\n    <application', 1)
    if "usesCleartextTraffic" not in s:
        s = s.replace("<application", '<application android:usesCleartextTraffic="true"', 1)
    return re.sub(r'android:label="[^"]*"', 'android:label="Factory Tantra"', s, count=1)


edit(Path("android/app/src/main/AndroidManifest.xml"), android, required=False)

# ------------------------------------------------------------------ iOS
plist = Path("ios/Runner/Info.plist")
if plist.exists():
    data = plistlib.loads(plist.read_bytes())
    data["CFBundleDisplayName"] = "Factory Tantra"
    data["CFBundleName"] = "Factory Tantra"
    data["NSCameraUsageDescription"] = "The camera is used to scan component QR codes."
    # iOS 14+ asks before an app talks to devices on the local network (the factory server).
    data["NSLocalNetworkUsageDescription"] = "Factory Tantra connects to your factory server on the local network."
    ats = dict(data.get("NSAppTransportSecurity", {}))
    ats["NSAllowsLocalNetworking"] = True          # plain http:// to the factory LAN
    if allow_http_any:
        ats["NSAllowsArbitraryLoads"] = True       # plain http:// to ANY host (e.g. a VPN host name) - less secure
    data["NSAppTransportSecurity"] = ats
    plist.write_bytes(plistlib.dumps(data))
    print(f"patched {plist}")
elif Path("ios").exists():
    problems.append("ios/Runner/Info.plist missing")


def pbx(s: str) -> str:
    # the Runner app targets only: RunnerTests keep their own suffix
    lines = []
    for ln in s.split("\n"):
        if "PRODUCT_BUNDLE_IDENTIFIER" in ln and "RunnerTests" not in ln:
            ln = re.sub(r"(PRODUCT_BUNDLE_IDENTIFIER = )[^;]+;", rf"\g<1>{bundle_id};", ln)
        ln = re.sub(r"(IPHONEOS_DEPLOYMENT_TARGET = )[0-9.]+;", rf"\g<1>{ios_min};", ln)
        lines.append(ln)
    return "\n".join(lines)


edit(Path("ios/Runner.xcodeproj/project.pbxproj"), pbx, required=Path("ios").exists())
edit(Path("ios/Podfile"), lambda s: re.sub(r"^#?\s*platform :ios, '[^']*'", f"platform :ios, '{ios_min}'", s, count=1, flags=re.M),
     required=False)

# the Flutter template test references a class that does not exist in this app
t = Path("test/widget_test.dart")
if t.exists() and "MyApp" in t.read_text():
    t.unlink()
    print("removed template test/widget_test.dart")

if problems:
    print("PROBLEMS:", *problems, sep="\n  ")
    sys.exit(1)
print(f"ready: bundle id {bundle_id}, iOS minimum {ios_min}")
