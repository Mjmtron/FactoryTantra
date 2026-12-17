# One-time setup (Windows PowerShell). Generates android/ for YOUR Flutter version and patches the manifest.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Get-Command flutter -ErrorAction SilentlyContinue)) { throw "Flutter not found on PATH. See the Installation Guide." }
if (-not (Test-Path android)) { flutter create --platforms=android --org com.factorytantra --project-name factory_tantra . }
$m = "android\app\src\main\AndroidManifest.xml"
$x = Get-Content $m -Raw
if ($x -notmatch 'android.permission.INTERNET') { $x = $x -replace '<application', "<uses-permission android:name=`"android.permission.INTERNET`"/>`n    <application" }
if ($x -notmatch 'android.permission.CAMERA') { $x = $x -replace '<application', "<uses-permission android:name=`"android.permission.CAMERA`"/>`n    <uses-feature android:name=`"android.hardware.camera`" android:required=`"false`"/>`n    <application" }
if ($x -notmatch 'usesCleartextTraffic') { $x = $x -replace '<application', '<application android:usesCleartextTraffic="true"' }
$x = $x -replace 'android:label="[^"]*"', 'android:label="Factory Tantra"'
Set-Content $m $x -Encoding utf8
# Flutter's template test refers to a MyApp class that does not exist here
if ((Test-Path test\widget_test.dart) -and (Select-String -Path test\widget_test.dart -Pattern 'MyApp' -Quiet)) { Remove-Item test\widget_test.dart }
flutter pub get
Write-Host "Done. Next: flutter analyze; flutter test; flutter run"
