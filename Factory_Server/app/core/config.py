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
    bcrypt_rounds: int = 12  # password hashing cost; tests lower it for speed. Keep >= 12 in production.


@lru_cache
def get_settings() -> Settings:
    return Settings()
