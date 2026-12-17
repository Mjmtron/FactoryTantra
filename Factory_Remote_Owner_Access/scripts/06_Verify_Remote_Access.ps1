<#
 Checks the HTTPS front door. Run on the owner's PC (through the VPN) or on the server:
   .\06_Verify_Remote_Access.ps1 -Url https://factory.lan [-Internet]
 With -Internet the script also confirms that the mobile login, API docs and unrelated routes are NOT reachable.
 Uses the Python checker in ..\tools\verify_remote.py when Python is installed, otherwise basic PowerShell checks.
#>
param([Parameter(Mandatory)][string]$Url, [switch]$Internet)
$py = Get-Command python -ErrorAction SilentlyContinue
if ($py) {
  $a = @((Join-Path $PSScriptRoot '..\tools\verify_remote.py'), $Url); if ($Internet) { $a += '--internet' }
  & python @a; exit $LASTEXITCODE
}
$fail = 0
function Check($name, [scriptblock]$t) { try { if (& $t) { Write-Host "  [PASS] $name" -ForegroundColor Green } else { Write-Host "  [FAIL] $name" -ForegroundColor Red; $script:fail++ } } catch { Write-Host "  [FAIL] $name ($($_.Exception.Message))" -ForegroundColor Red; $script:fail++ } }
$r = Invoke-WebRequest -Uri "$Url/owner-console/" -UseBasicParsing
Check 'console page loads' { $r.StatusCode -eq 200 }
Check 'Content-Security-Policy present' { [bool]$r.Headers['Content-Security-Policy'] }
Check 'X-Frame-Options DENY' { $r.Headers['X-Frame-Options'] -eq 'DENY' }
Check 'HSTS present' { [bool]$r.Headers['Strict-Transport-Security'] }
if ($Internet) {
  foreach ($p in '/auth/login', '/docs', '/openapi.json', '/users') {
    Check "$p is not reachable from the internet" { try { Invoke-WebRequest -Uri "$Url$p" -UseBasicParsing -ErrorAction Stop | Out-Null; $false } catch { $_.Exception.Response.StatusCode.value__ -in 404, 403 } }
  }
}
if ($fail) { exit 1 }
