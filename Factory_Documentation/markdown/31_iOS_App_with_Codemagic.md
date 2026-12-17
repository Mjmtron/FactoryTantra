# Getting the iOS App with Codemagic

You cannot build an iPhone app on Windows or Linux: Apple only allows it on a Mac. **Codemagic** is a cloud service that rents you a Mac for a few
minutes per build. You push the project to GitHub, Codemagic builds it, signs it and sends it to **TestFlight**, and your staff install it on their iPhones.
This guide uses the `codemagic.yaml`, `tool/ci_prepare.sh` and `tool/ci_patch.py` files that are inside the Android Studio project ZIP.

## Read this first - honest limits
| Topic | Reality |
|---|---|
| **Apple fee** | To install an app on other people's iPhones (TestFlight or ad hoc) you need an **Apple Developer Program** membership (paid yearly; about US$99 - check Apple's site for the current price and for your country). This is the one cost in the project that is not avoidable; the "no paid services" rule of the server does not apply to Apple. A free Apple ID can only run the app on your own iPhone through Xcode on a Mac, for 7 days at a time - Codemagic cannot help with that. |
| **Codemagic cost** | A personal account has **500 free build minutes per month on macOS M2**, 1 build at a time, build history and files kept 30 days (Codemagic's published pricing; check codemagic.io/pricing). Linux and Windows machines have no free minutes, which is why the workflows use `mac_mini_m2`. Beyond 500 minutes it is pay-as-you-go. |
| **Never run** | **Nobody has built this app for iOS yet.** `codemagic.yaml` was checked only as valid YAML; `ci_patch.py` was tested only on files shaped like Flutter's templates, not on real `flutter create` output; the iOS behaviour of the plugins (camera scanner, file picker, secure storage, SQLite, share) is untested. Expect the first build or two to fail on a small thing. Section 9 lists the usual ones. |
| **The Flutter code itself** | The V2.1 screens have never been compiled (see `26_Testing_Report`). Workflow 1 below finds those problems for you, with no Apple account. |

## 1. What the iOS build needs from this project (done by `tool/ci_patch.py`)
- `android/` and `ios/` are **generated** by `flutter create` for Codemagic's Flutter version (they are not stored in the ZIP or in git).
- iOS app name "Factory Tantra"; your **bundle id** (for example `com.yourfactory.tantra`) written into the Xcode project.
- `Info.plist`: camera text (QR scanning), **local-network text** (iOS 14+ asks permission before an app talks to the factory server on the Wi-Fi),
  and an App Transport Security setting that allows plain `http://` to local-network addresses. Setting `ALLOW_HTTP_ANY: "true"` in the YAML also allows plain
  http to any host name (for example a VPN host name) - less secure; prefer HTTPS.
- Minimum iOS version **15.5** (`IOS_MIN`): chosen because the camera scanner package may require a recent iOS. This is an assumption; if CocoaPods reports a different
  minimum, change `IOS_MIN` in `tool/ci_prepare.sh` (or the environment variable). iOS 15 covers iPhone 6s and newer.

## 2. Put the project on GitHub
Codemagic builds from a Git repository (GitHub, GitLab or Bitbucket); it cannot take a ZIP.
```bash
cd Factory_Android_Studio_Project
git init
git add .
git commit -m "Factory Tantra V2.1 app"
# create an EMPTY PRIVATE repository on github.com, then:
git remote add origin https://github.com/<you>/factory-tantra-app.git
git branch -M main
git push -u origin main
```
The included `.gitignore` keeps `android/`, `ios/`, build folders and any signing files out of git. **Never commit** `.p8`, `.p12`, `.jks` or `.mobileprovision` files.

## 3. Create the Codemagic account and add the app
1. Go to codemagic.io, sign in with your GitHub account (personal account, no card needed for the free tier).
2. **Add application** -> choose your repository -> project type **Flutter App** -> choose the configuration **codemagic.yaml** (not the workflow editor).
3. Codemagic reads `codemagic.yaml` from the repository. You will see two workflows: *Check code + Android APK* and *iOS - TestFlight*.

## 4. Workflow 1 - compile check and Android APK (no Apple account)
Edit `BUNDLE_ID` in `codemagic.yaml` (any reverse-domain name you own or invent, lower case, no underscores, for example `com.yourfactory.tantra`), commit, push,
then **Start new build** -> *check-and-android*. It generates the platform folders, runs `flutter analyze` and `flutter test`, and builds `app-release.apk`.
- Red build: open the failing step; the log shows the file and line. Send it to your developer (or to a new chat with the handoff file) to fix. This is the quickest way to
  find out whether the V2.1 screens compile.
- Green build: download the APK under **Artifacts** (kept 30 days) and install it on an Android phone.
Fix this workflow until it is green **before** spending time on the Apple steps.

## 5. Apple side (once)
1. Enrol in the **Apple Developer Program** at developer.apple.com (needs an Apple ID with two-factor authentication; approval can take from minutes to a couple of days).
2. Open **App Store Connect** -> **My Apps** -> **+** -> **New App**: platform iOS, name "Factory Tantra", language, **bundle ID = the same value as `BUNDLE_ID`**
   (if it is not in the list, register it first at developer.apple.com -> Certificates, Identifiers & Profiles -> Identifiers -> + -> App IDs), any SKU.
3. Create an API key: App Store Connect -> **Users and Access** -> **Integrations** -> **App Store Connect API** -> **Team Keys** -> **+**, name "Codemagic", access
   **App Manager**. **Download the `.p8` file - Apple lets you download it only once.** Write down the **Issuer ID** (top of the page) and the **Key ID**.
4. Add your testers: App Store Connect -> **Users and Access** -> invite each person (role "Developer" or "Marketing" is enough to be an internal tester) -> they accept the email invitation ->
   then **TestFlight** -> **Internal Testing** -> create a group -> add them. Internal testers (Apple allows up to 100) can install builds without an Apple review.

## 6. Connect Codemagic to Apple
In Codemagic: your **Personal account -> Integrations -> App Store Connect -> Connect** (wording may differ slightly between versions of the site).
Name it `Codemagic`, enter Issuer ID and Key ID, upload the `.p8`. This single key lets Codemagic create the signing certificate and provisioning profile for you
("automatic code signing") and upload the build to TestFlight.

## 7. Workflow 2 - build, sign, upload
1. In `codemagic.yaml` edit the values marked `<-- EDIT`: `integrations.app_store_connect` (the name from step 6), `ios_signing.bundle_identifier` (a literal value - it must be
   identical to `BUNDLE_ID`), `BUNDLE_ID`.
2. Commit and push. In Codemagic start **ios-testflight**. About 15-30 minutes of macOS time per build is typical; the first one may be slower.
3. When it finishes, the build appears in App Store Connect -> TestFlight (after Apple's automatic processing, usually 5-30 minutes). If it asks about **export compliance**,
   the app only uses standard HTTPS/TLS and the operating system's encryption: answer according to Apple's questions (ask your developer if unsure).
4. On each iPhone: install the **TestFlight** app from the App Store, sign in with the Apple ID that was invited, open the invitation, **Install**.
5. The build number is set automatically (`$BUILD_NUMBER`), so every new run is accepted. TestFlight builds expire after a limited time (Apple currently says 90 days) - rebuild before then.
   To update the app: push the change, run the workflow again, testers get the update in TestFlight.

## 8. First launch on the iPhone
1. iOS asks to **find and connect to devices on your local network** - tap **Allow** (if you tapped Don't Allow: Settings -> Factory Tantra -> Local Network -> on).
   Without it the phone cannot reach the factory server.
2. Enter the server address (for example `http://192.168.1.20:8000`) on the sign-in screen. The phone must be on the factory Wi-Fi, or connected through your VPN
   (install the WireGuard app on the iPhone; see `06_Network_VPN_Remote_Access`).
3. Camera: the first QR scan asks for camera permission (Settings -> Factory Tantra -> Camera to change it).

## 9. Problems you may meet
| Symptom (build log or phone) | Likely cause and fix |
|---|---|
| `flutter analyze` / compile error in a V2.1 file | A code problem, not Codemagic. Fix the file (see Workflow 1). |
| "No matching provisioning profile" / signing errors | `bundle_identifier` in the YAML does not match the App Store Connect app, or the API key role is not App Manager. |
| "Could not find an app with that bundle id" on upload | Create the app record in App Store Connect (step 5.2) with exactly that bundle id. |
| CocoaPods: "required a higher minimum deployment target" | Raise `IOS_MIN` (for example 16.0) in `tool/ci_prepare.sh` or as a variable. |
| `ci_patch.py` prints PROBLEMS | A file the script edits has a different layout in your Flutter version; send the log to your developer. |
| Build number already used | Should not happen with `$BUILD_NUMBER`; if you also uploaded builds by hand, raise `--build-number`. |
| Build stops: out of free minutes | 500 per month on a personal account; wait for the 1st of the month or pay for minutes. |
| App opens but cannot connect (error -1022 / "App Transport Security") | The address is plain http to a host *name*. Use the IP address, HTTPS, or set `ALLOW_HTTP_ANY: "true"`. |
| App cannot reach the server only on iPhone | Local Network permission was refused (step 8.1) or the iPhone is on mobile data without VPN. |
| QR scanner black screen | Camera permission refused, or the scanner plugin needs a newer iOS than `IOS_MIN`. |

## 10. Other ways, for completeness
- **Ad hoc distribution** (register each iPhone's UDID in the Apple Developer portal, up to 100 devices per year, no TestFlight): possible with the same Apple membership by changing
  `distribution_type` to `ad_hoc` in `ios_signing`; follow Codemagic's current ad hoc documentation. Not prepared or tested here.
- **A borrowed or rented Mac**: run `tool/bootstrap.sh`, open `ios/Runner.xcworkspace` in Xcode, sign in with your Apple ID, run on a connected iPhone. Works with a free Apple ID for 7 days at a time.
- **Android only**: if few staff use iPhones, giving them a cheap Android phone avoids the Apple fee entirely.

## 11. Security
The `.p8` key can publish apps under your Apple account: keep it private, store it only in Codemagic (it keeps it encrypted), never put it in git, and revoke it in App Store Connect
if it leaks. The factory server stays on your own computer; Codemagic only ever sees the app's source code, never your factory data.

## 12. Checklist
1. Project in a private GitHub repo. 2. `check-and-android` is green. 3. Apple Developer membership active. 4. App record + API key created. 5. Key connected in Codemagic.
6. YAML values edited. 7. `ios-testflight` green. 8. Testers invited, TestFlight installed. 9. Allow Local Network, enter server address, sign in.
