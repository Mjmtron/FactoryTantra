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
    retention_audit_days: int = 90                  # audit_logs rows
    retention_sessions_days: int = 15               # login sessions (refresh tokens live 14 days) / revoked ones after 7
    retention_excel_days: int = 30                  # previewed / rejected / failed Excel imports (rows + stored file)
    retention_excel_applied_days: int = 90          # applied imports older than this keep only their summary (not the latest of an order)
    retention_orphan_file_days: int = 7             # uploaded files no database row points at
    retention_backups_keep: int = 14                # newest backup ZIPs to keep
    bcrypt_rounds: int = 12  # password hashing cost; tests lower it for speed. Keep >= 12 in production.


@lru_cache
def get_settings() -> Settings:
    return Settings()
