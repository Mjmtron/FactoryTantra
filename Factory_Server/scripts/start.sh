#!/usr/bin/env bash
cd "$(dirname "$0")/.."; PORT="${TANTRA_PORT:-8000}"; mkdir -p storage/logs
if [[ -f storage/tantra.pid ]] && kill -0 "$(cat storage/tantra.pid)" 2>/dev/null; then echo "Already running (pid $(cat storage/tantra.pid))"; exit 0; fi
nohup .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --proxy-headers >> storage/logs/server.log 2>&1 &
echo $! > storage/tantra.pid; sleep 3
kill -0 "$(cat storage/tantra.pid)" 2>/dev/null && echo "Started on port $PORT (pid $(cat storage/tantra.pid))" || { echo "Failed to start - see storage/logs/server.log"; exit 1; }
