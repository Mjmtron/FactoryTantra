param([int]$Port = 8000)
Set-Location (Split-Path -Parent $PSScriptRoot); New-Item -ItemType Directory -Force storage\logs | Out-Null
if (Test-Path storage\tantra.pid) { $p = Get-Process -Id (Get-Content storage\tantra.pid) -ErrorAction SilentlyContinue; if ($p) { Write-Host "Already running (pid $($p.Id))"; exit 0 } }
$proc = Start-Process -FilePath .\.venv\Scripts\uvicorn.exe -ArgumentList "app.main:app --host 0.0.0.0 --port $Port --proxy-headers" `
  -RedirectStandardOutput storage\logs\server.log -RedirectStandardError storage\logs\server.err.log -WindowStyle Hidden -PassThru
$proc.Id | Set-Content storage\tantra.pid; Start-Sleep 3
if (Get-Process -Id $proc.Id -ErrorAction SilentlyContinue) { Write-Host "Started on port $Port (pid $($proc.Id))" } else { Write-Host "Failed - see storage\logs\server.err.log"; exit 1 }
