"""Centralised, environment-based configuration (see .env.example)."""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Factory Tantra Server"
    database_url: str = "postgresql+psycopg://tantra:tantra_dev_pw@localhost:5432/factory_tantra"
    secret_key: str = "CHANGE_ME_IN_PRODUCTION"
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    storage_dir: str = "storage"
    max_upload_mb: int = 25
    allowed_upload_ext: str = ".pdf,.png,.jpg,.jpeg,.dxf,.dwg,.xlsx,.csv,.txt"
    rate_limit_login: str = "10/minute"
    rate_limit_default: str = "300/minute"
    cors_origins: str = "*"
    # v2.2 weekly clean-up (services/retention.py). Days; 0 disables that rule. Production / stock ledgers are never touched.
    retention_enabled: bool = True
    retention_interval_days: int = 7
    retention_notifications_read_days: int = 7      # read notifications
    retention_notifications_all_days: int = 30      # any notification, read or not
    retention_audit_days: int = 0                   # audit_logs rows. v3.0: 0 = keep (audit trail is protected); set a number of days to opt in
    retention_sessions_days: int = 15               # login sessions (refresh tokens live 14 days) / revoked ones after 7
    retention_excel_days: int = 30                  # previewed / rejected / failed Excel imports (rows + stored file)
    retention_excel_applied_days: int = 90          # applied imports older than this keep only their summary (not the latest of an order)
    retention_orphan_file_days: int = 7             # uploaded files no database row points at
    retention_backups_keep: int = 14                # newest backup ZIPs to keep
    # v3.0 Storage Guardian defaults (owner/admin can override at runtime through PUT /storage/config)
    sg_tmp_hours: int = 24                # files in storage/tmp
    sg_failed_upload_days: int = 7        # fragments / failed uploads in storage/uploads_tmp
    sg_debug_log_days: int = 30           # rotated logs in storage/logs
    sg_cache_max_mb: int = 500            # preview/thumbnail cache is evicted (oldest first) beyond this size
    sg_require_backup_hours: int = 48     # DB-row clean-up needs a verified backup newer than this (0 = not required)
    sg_warn_disk_pct: int = 85
    sg_warn_db_gb: int = 20
    sg_warn_total_gb: int = 100
    backup_secondary_dir: str = ""        # second location for backups (other drive / network share). Strongly recommended
    # v3.0 remote owner desktop access
    web_session_hours: int = 12           # browser sessions end after this long, whatever the activity
    web_require_https: bool = False       # true: browser login is refused over plain http (except localhost). Set true for internet-facing proxies
    drawing_allowed_roots: str = ""   # v3.1: ';'-separated approved server directories for drawing folders. Empty = any folder an administrator names
    drawing_check_timeout_s: int = 5  # v3.1: a network share that does not answer within this time is reported "unavailable" instead of hanging
    drawing_scan_minutes: int = 30   # v3.0 background drawing-vault rescan (stat-only; unchanged files are not re-read). 0 disables.
    allow_service_restart: bool = False   # V4.0: true ONLY when the server runs under the Windows service / supervisor that restarts it after exit
    service_name: str = "FactoryTantra"   # V4.0: name shown in diagnostics (the installed Windows service / scheduled task)
    bcrypt_rounds: int = 12  # password hashing cost; tests lower it for speed. Keep >= 12 in production.


@lru_cache
def get_settings() -> Settings:
    return Settings()
