"""Tiny key/value settings stored in the database (app_settings)."""
from sqlalchemy.orm import Session
from app.models import AppSetting

AUTO_ASSIGN = "auto_assign_enabled"
REQUIRE_MACHINE = "require_machine_entry"


def get_setting(db: Session, key: str, default: str = "") -> str:
    row = db.get(AppSetting, key)
    return row.value if row else default


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row:
        row.value = value
    else:
        db.add(AppSetting(key=key, value=value))
    db.flush()


def auto_assign_enabled(db: Session) -> bool:
    return get_setting(db, AUTO_ASSIGN, "false") == "true"


def require_machine_enabled(db: Session) -> bool:
    """When ON, production on a stage flagged requires_machine must name the machine (default OFF: old behaviour)."""
    return get_setting(db, REQUIRE_MACHINE, "false") == "true"
