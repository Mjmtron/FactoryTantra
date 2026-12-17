#!/usr/bin/env bash
# Starts Factory Tantra with the system Python (no virtual environment needed). First run sets everything up.
cd "$(dirname "$0")"
PY="$(command -v python3 || command -v python)"
[ -n "$PY" ] || { echo "Python 3.10+ is not installed. Ubuntu/Debian: sudo apt install python3 python3-pip"; exit 1; }
exec "$PY" run_server.py "$@"
