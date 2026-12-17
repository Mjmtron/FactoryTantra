param([int]$Port = 8000)
try { $r = Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 5; Write-Host "OK $($r | ConvertTo-Json -Compress)"; exit 0 }
catch { Write-Host "UNHEALTHY: $($_.Exception.Message)"; exit 1 }
