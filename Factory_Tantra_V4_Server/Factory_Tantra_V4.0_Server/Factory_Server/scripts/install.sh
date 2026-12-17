#!/usr/bin/env bash
# Factory Tantra server installer for Linux (Ubuntu/Debian tested path).
#   ./scripts/install.sh --owner-user owner --owner-name "Factory Owner"           (prompts for the password)
#   ./scripts/install.sh --owner-user owner --owner-name "Owner" --service         (also installs systemd autostart + nightly backup)
# Env overrides: TANTRA_DB_NAME TANTRA_DB_USER TANTRA_PORT TANTRA_OWNER_PASSWORD (non-interactive installs)
set -euo pipefail
cd "$(dirname "$0")/.."
DB_NAME="${TANTRA_DB_NAME:-factory_tantra}"; DB_USER="${TANTRA_DB_USER:-tantra}"; PORT="${TANTRA_PORT:-8000}"
OWNER_USER=""; OWNER_NAME=""; SERVICE=0
while [[ $# -gt 0 ]]; do case "$1" in
  --owner-user) OWNER_USER="$2"; shift 2;; --owner-name) OWNER_NAME="$2"; shift 2;;
  --service) SERVICE=1; shift;; *) echo "Unknown option $1"; exit 2;; esac; done
[[ -n "$OWNER_USER" && -n "$OWNER_NAME" ]] || { echo "Usage: $0 --owner-user NAME --owner-name \"Full Name\" [--service]"; exit 2; }

say() { printf '\n==> %s\n' "$*"; }
command -v python3 >/dev/null || { echo "python3 missing: sudo apt install python3 python3-venv python3-pip"; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' || { echo "Python 3.10+ required"; exit 1; }
command -v psql >/dev/null || { echo "PostgreSQL missing: sudo apt install postgresql postgresql-contrib"; exit 1; }
as_pg() { if command -v sudo >/dev/null; then sudo -u postgres "$@"; else su postgres -c "$(printf '%q ' "$@")"; fi; }

say "Python environment"
# A virtual environment is preferred, but not required: without python3-venv the system Python is used instead.
PY=""
if [[ -x .venv/bin/python ]]; then PY=".venv/bin/python"
elif python3 -m venv .venv >/dev/null 2>&1; then PY=".venv/bin/python"
else rm -rf .venv; PY="$(command -v python3)"; echo "python3-venv is not installed - using the system Python (sudo apt install python3-venv gives you an isolated environment)"; fi
if [[ "$PY" == ".venv/bin/python" ]]; then
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r requirements.txt
else
  "$PY" -m pip install --quiet -r requirements.txt 2>/dev/null || "$PY" -m pip install --quiet --break-system-packages -r requirements.txt || "$PY" -m pip install --quiet --user -r requirements.txt
fi
PYABS="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")"

say "Configuration (.env)"
if [[ ! -f .env ]]; then
  DB_PASS="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
  SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  sed -e "s#CHANGE_ME_DB_PASSWORD#${DB_PASS}#" -e "s#/factory_tantra#/${DB_NAME}#" -e "s#//tantra:#//${DB_USER}:#" \
      -e "s#CHANGE_ME_IN_PRODUCTION#${SECRET}#" .env.example > .env
  chmod 600 .env
else
  echo ".env already exists - keeping it"
fi
DB_PASS="$("$PY" -c "from sqlalchemy.engine import make_url; from app.core.config import get_settings; print(make_url(get_settings().database_url).password)")"

say "PostgreSQL database"
as_pg psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='${DB_USER}'" | grep -q 1 || \
  as_pg psql -c "CREATE USER ${DB_USER} WITH PASSWORD '${DB_PASS}'"
as_pg psql -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1 || \
  as_pg psql -c "CREATE DATABASE ${DB_NAME} OWNER ${DB_USER}"

say "Database migrations"
"$PY" -m alembic upgrade head

say "Owner account"
if [[ -n "${TANTRA_OWNER_PASSWORD:-}" ]]; then
  "$PY" -m scripts.create_owner --username "$OWNER_USER" --full-name "$OWNER_NAME" --password "$TANTRA_OWNER_PASSWORD" || true
else
  "$PY" -m scripts.create_owner --username "$OWNER_USER" --full-name "$OWNER_NAME" || true
fi

if [[ "$SERVICE" == 1 ]]; then
  say "systemd service + nightly backup"
  HERE="$(pwd)"; RUN_USER="${SUDO_USER:-$(whoami)}"
  sed -e "s#__PY__#${PYABS}#g" -e "s#__DIR__#${HERE}#g" -e "s#__USER__#${RUN_USER}#g" -e "s#__PORT__#${PORT}#g" deploy/tantra.service > /tmp/tantra.service
  sudo cp /tmp/tantra.service /etc/systemd/system/tantra.service
  sudo systemctl daemon-reload && sudo systemctl enable --now tantra
  ( crontab -l 2>/dev/null | grep -v 'scripts.backup' ; echo "0 2 * * * cd ${HERE} && ${PYABS} -m scripts.backup >> storage/backups/backup.log 2>&1" ) | crontab -
fi

say "Done. Start with ./scripts/start.sh  (or it is already running as a service). Health: ./scripts/health.sh"
echo "API docs once running: http://<this-computer-ip>:${PORT}/docs"
