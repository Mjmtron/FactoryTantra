#!/usr/bin/env bash
# Starts the server in the background. Uses .venv if there is one, otherwise the system Python. First do the one-time setup with:  python3 run_server.py
cd "$(dirname "$0")/.."; PORT="${TANTRA_PORT:-8000}"; mkdir -p storage/logs
PY=".venv/bin/python"; [ -x "$PY" ] || PY="$(command -v python3 || command -v python)"
[ -n "$PY" ] || { echo "Python not found"; exit 1; }
"$PY" -c "import uvicorn, fastapi" 2>/dev/null || { echo "Packages are missing. Run once:  $PY run_server.py   (it installs and sets everything up)"; exit 1; }
if [[ -f storage/tantra.pid ]] && kill -0 "$(cat storage/tantra.pid)" 2>/dev/null; then echo "Already running (pid $(cat storage/tantra.pid))"; exit 0; fi
nohup "$PY" -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --proxy-headers >> storage/logs/server.log 2>&1 &
echo $! > storage/tantra.pid; sleep 4
kill -0 "$(cat storage/tantra.pid)" 2>/dev/null && echo "Started on port $PORT (pid $(cat storage/tantra.pid))" || { echo "Failed to start - last lines of storage/logs/server.log:"; tail -n 8 storage/logs/server.log; echo "Run  $PY run_server.py --check  for a diagnosis."; exit 1; }
