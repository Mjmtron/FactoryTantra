#!/usr/bin/env bash
cd "$(dirname "$0")/.."
PID="$(cat storage/tantra.pid 2>/dev/null || true)"
if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  for _ in $(seq 1 20); do kill -0 "$PID" 2>/dev/null || break; sleep 0.5; done   # wait up to 10 s for graceful exit
  if kill -0 "$PID" 2>/dev/null; then kill -9 "$PID"; echo "Force-stopped"; else echo "Stopped"; fi
else
  echo "Not running"
fi
rm -f storage/tantra.pid
