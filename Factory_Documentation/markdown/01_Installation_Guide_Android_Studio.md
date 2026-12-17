# Installation Guide - Android Studio, Flutter and the Mobile App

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

1. Extract `Android_Studio_Project.zip` to a folder without spaces, e.g. `C:\dev\factory_tantra`.
2. Open a terminal **in that folder** and run:
   - Linux/macOS: `./tool/bootstrap.sh`
   - Windows PowerShell: `powershell -ExecutionPolicy Bypass -File .\tool\bootstrap.ps1`

   What this does: it asks Flutter to generate the `android/` folder that matches **your** Flutter version, allows the app
   to use the network (and plain `http://` on the factory LAN), names the app "Factory Tantra", and runs `flutter pub get`
   (downloads the libraries).
3. Check the code: `flutter analyze` then `flutter test`.
   **Important:** this project was written without access to the Flutter compiler. If `flutter analyze` reports errors,
   they are expected to be small (a renamed API, a missing import). Send the messages to your developer or fix them in the
   file shown; none require redesigning anything.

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
