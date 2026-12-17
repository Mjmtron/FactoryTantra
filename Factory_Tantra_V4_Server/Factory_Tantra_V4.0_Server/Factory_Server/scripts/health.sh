#!/usr/bin/env bash
# Exit 0 when healthy, 1 otherwise. Cron example:  */5 * * * * /path/scripts/health.sh || /path/scripts/restart.sh
PORT="${TANTRA_PORT:-8000}"
if OUT="$(curl -fsS -m 5 "http://127.0.0.1:${PORT}/health" 2>&1)"; then echo "OK $OUT"; exit 0; else echo "UNHEALTHY: $OUT"; exit 1; fi
