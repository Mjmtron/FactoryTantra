param([int]$Port = 8000)
# Starts the server in the background. Uses .venv if there is one, otherwise the system Python.
Set-Location (Split-Path -Parent $PSScriptRoot); New-Item -ItemType Directory -Force storage\logs | Out-Null
$py = if (Test-Path .\.venv\Scripts\python.exe) { (Resolve-Path .\.venv\Scripts\python.exe).Path } elseif (Get-Command py -ErrorAction SilentlyContinue) { 'py' } else { 'python' }
$pyArgs = if ($py -eq 'py') { @('-3') } else { @() }
& $py @pyArgs -c "import uvicorn, fastapi" 2>$null
if ($LASTEXITCODE -ne 0) { Write-Host "Packages are missing. Run once:  $py run_server.py   (or double-click start_server.bat)"; exit 1 }
if (Test-Path storage\tantra.pid) { $p = Get-Process -Id (Get-Content storage\tantra.pid) -ErrorAction SilentlyContinue; if ($p) { Write-Host "Already running (pid $($p.Id))"; exit 0 } }
$proc = Start-Process -FilePath $py -ArgumentList ($pyArgs + @('-m','uvicorn','app.main:app','--host','0.0.0.0','--port',"$Port",'--proxy-headers')) `
  -RedirectStandardOutput storage\logs\server.log -RedirectStandardError storage\logs\server.err.log -WindowStyle Hidden -PassThru
$proc.Id | Set-Content storage\tantra.pid; Start-Sleep 4
if (Get-Process -Id $proc.Id -ErrorAction SilentlyContinue) { Write-Host "Started on port $Port (pid $($proc.Id))" } else { Write-Host "Failed - see storage\logs\server.err.log"; Get-Content storage\logs\server.err.log -Tail 8; exit 1 }
