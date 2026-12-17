# Installation Guide - Android Studio, Flutter and the Mobile App

> **V3.0:** this guide still applies. Differences for V3 (upgrade rehearsal, new settings, HTTPS option, what to run first on the Flutter project) are in guides 59 and 60.

For someone with basic computer knowledge. Do the steps in order. Time: about 1-2 hours the first time
(mostly downloads).

## 1. What you need

- A Windows 10/11, macOS or Linux computer with at least 8 GB RAM and 20 GB free disk.
- An Android phone (Android 8+) with a USB cable, **or** just build the APK and copy it to phones.
- Internet for the one-time downloads.

## 2. Install Android Studio

1. Download Android Studio from developer.android.com/studio and run the installer (keep defaults).
2. Start it; the setup wizard installs the **Android SDK**. Accept the licences.
3. Open **More Actions -> SDK Manager -> SDK Tools** and make sure these are ticked: *Android SDK Command-line Tools*,
   *Android SDK Platform-Tools*. Click **Apply**.
4. Open **Plugins** and install **Flutter** (this also installs **Dart**). Restart Android Studio.

## 3. Install the Flutter SDK

1. Download the stable Flutter SDK from docs.flutter.dev/get-started/install and unzip it to a simple folder with no
   spaces, e.g. `C:\src\flutter` or `~/dev/flutter`.
2. Add the `flutter/bin` folder to your **PATH** (Windows: *Edit environment variables -> Path -> New*).
3. Open a **new** terminal and run `flutter doctor`. Follow what it says until the **Flutter** and **Android toolchain**
   lines show a tick (run `flutter doctor --android-licenses` and answer `y`). Chrome/Visual Studio/Xcode warnings can be
   ignored for Android-only use.

## 4. Extract and prepare the project

1. Extract `Factory_Android_Studio_Project.zip` to a folder without spaces, e.g. `C:\dev\factory_tantra`.
2. Open a terminal **in that folder** and run:
   - Linux/macOS: `./tool/bootstrap.sh`
   - Windows PowerShell: `powershell -ExecutionPolicy Bypass -File .\tool\bootstrap.ps1`

   What this does: it asks Flutter to generate the `android/` folder that matches **your** Flutter version, allows the app
   to use the network (and plain `http://` on the factory LAN), names the app "Factory Tantra", and runs `flutter pub get`
   (downloads the libraries).
3. Check the code: `flutter analyze` then `flutter test`.
   **Important (V2.1):** the first app version was compiled and analysed on your machine (no errors in `lib/`, 13 tests passed).
   **All screens added or changed for V2.1 have never been compiled** - the Flutter SDK was not reachable where they were written.
   Run `flutter analyze` and `flutter test` first and send / fix the messages. Expect small things (a renamed API, a missing import, a
   deprecation). The pure-Dart core (`lib/core`) and the form / Excel logic *were* analysed and run against a live server.
   New or changed files: `lib/core/forms`, `lib/core/v21`, `lib/data/prefs_draft_store.dart`, `features/worker/{available_tasks,availability_card,progress_sheet}`,
   `features/team/preferences_screen`, `features/inventory/{stock_home,sheet_inventory}_screen`, `features/orders/{excel_sync,order_structure,scan,drawing_viewer}_screen`,
   `features/owner/system_health_screen`, `features/settings/sync_status_screen`, small edits in `home_shell`, `more_menu`, `orders_screen`, `order_detail_screen`, `attachments_sheet`, `worker_profile_screen`, `worker_home_screen`.

## 5. Open it in Android Studio

*File -> Open* and choose the project folder. Wait for "Gradle sync" and "Indexing" to finish (bottom bar).
If Android Studio asks to "Get dependencies", click it.

## 6. Connect a phone and run

1. On the phone: *Settings -> About phone -> tap Build number 7 times* to enable Developer options, then
   *Developer options -> USB debugging = On*.
2. Plug in the phone, accept the "Allow USB debugging" prompt.
3. In Android Studio pick your phone at the top (device selector) and press the green **Run** button, or in a terminal:
   `flutter run`.
4. First screen: **Connect to your factory**. Enter the server address, e.g. `192.168.1.50:8000`, press **TEST & SAVE**,
   then sign in.

## 7. Build the APK and install it on phones

1. Terminal in the project folder: `flutter build apk --release`
2. The file is `build/app/outputs/flutter-apk/app-release.apk`.
3. Copy it to a phone (USB, WhatsApp, Drive...). Open it on the phone; allow "Install unknown apps" for the app you opened
   it from. Repeat for each employee phone.

Release builds signed with Flutter's default debug key are fine for in-house use. If you ever publish to the Play Store,
create a proper keystore (docs.flutter.dev/deployment/android).

## 8. Updating later

Change the code, rebuild the APK (step 7) and reinstall over the old one - data on the server and the phone's queue stay.

## Troubleshooting quick list

| Problem | Fix |
|---|---|
| `flutter: command not found` | PATH not set; open a new terminal after editing PATH |
| `flutter doctor` Android licences | `flutter doctor --android-licenses` |
| "Gradle sync failed" | Open Android Studio *File -> Invalidate Caches*, then rebuild; ensure internet is on for first sync |
| Phone not listed | Try another USB cable/port; accept the debugging prompt; `adb devices` should list it |
| App says cannot reach server | Phone and computer on the same Wi-Fi? Server running? Windows Firewall allows port 8000? See `07_Troubleshooting_Guide` |
| `Unsupported Gradle/Kotlin version` | Re-run bootstrap after `flutter upgrade`, or delete the `android/` folder and bootstrap again |


## iPhone?
See `31_iOS_App_with_Codemagic` (cloud Mac build, TestFlight; needs an Apple Developer membership). `tool/bootstrap.sh` now also works on macOS.

## V2.1 additions to know about
- **QR scanning** uses the `mobile_scanner` package and the CAMERA permission; `tool/bootstrap` adds the permission to the manifest. If the camera
  does not work, the scan screen lets you type the code (`TANTRA:C:123`).
- **Server address**: first launch asks for it, e.g. `http://192.168.1.20:8000` (or the VPN address). Change it later under the sign-in screen.
- **Build**: `flutter build apk --release` -> `build/app/outputs/flutter-apk/app-release.apk`; install on each phone.
- **Live checks of the core against a running server** (needs the server with demo data and an owner):
  `dart run tool/verify_core.dart http://SERVER:8000` (41 checks) and `dart run tool/verify_v21.dart http://SERVER:8000` (47 checks).
  Both expect freshly seeded data (see `23_Developer_Notes`).


## V2.3
Build steps are unchanged (`tool/bootstrap`, `flutter pub get`, `flutter analyze`, `flutter test`, `flutter build apk`). V2.3 adds `lib/features/awi/` and `lib/core/v23/`. **The screens were never compiled in the build environment** (the Dart core under them was analysed and run live): run `flutter analyze` and `flutter test` first and expect small fixes (guide 26 lists exactly what is unverified).
