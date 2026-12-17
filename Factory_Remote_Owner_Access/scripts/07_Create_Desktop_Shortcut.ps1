<# Creates a desktop shortcut that opens the Owner Console in its own window (Microsoft Edge/Chrome app mode). Run on the OWNER'S PC. #>
param([Parameter(Mandatory)][string]$Url)
$target = "$Url/owner-console/"
$desk = [Environment]::GetFolderPath('Desktop')
$browser = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut("$desk\Factory Tantra Owner.lnk")
if ($browser) { $lnk.TargetPath = $browser; $lnk.Arguments = "--app=$target" } else { $lnk.TargetPath = $target }
$lnk.Save()
Write-Host "Shortcut created on the desktop: $target"
