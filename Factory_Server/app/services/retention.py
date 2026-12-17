"""Weekly clean-up: keeps the database and the storage folder small without ever touching real history.

REMOVED (all configurable in .env, see config.py):
  * notifications: read ones after 7 days, any after 30 days
  * audit_logs older than 90 days
  * login sessions older than the refresh-token life (+1 day), revoked sessions after 7 days
  * Excel imports that were only previewed / rejected / failed (rows, change lists and the stored file) after 30 days;
    applied imports older than 90 days keep their summary but drop the heavy row/change data and the stored file
    (except the newest import of each order, which revision comparison needs)
  * uploaded files that no database row points at (orphans), after 7 days
  * old backup ZIPs beyond the newest 14
  * then VACUUM (ANALYZE) so the freed space is reused.
NEVER REMOVED: production_logs, inventory_transactions, workflow_history, xp_awards, orders, components, users, stock items.
Runs automatically once a week from the server (and at start-up if a week has passed); `python -m scripts.cleanup` and the
owner's POST /system/retention/run do the same on demand. dry_run=True only counts.
"""
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.models import (Attachment, AuditLog, ExcelImportChange, ExcelImportSession, Notification, UserSession)
from app.services.settings import get_setting, set_setting

log = logging.getLogger("tantra.retention")
LAST_RUN = "retention_last_run"
LAST_RESULT = "retention_last_result"
VACUUM_TABLES = ("notifications", "audit_logs", "user_sessions", "excel_import_sessions", "excel_import_changes", "attachments")


def _cut(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


def _count(db: Session, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _rm_file(path: str | Path | None) -> bool:
    try:
        if path and Path(path).is_file():
            Path(path).unlink()
            return True
    except OSError:
        log.warning("could not delete %s", path)
    return False


def run_cleanup(db: Session, dry_run: bool = False) -> dict:
    s = get_settings()
    res: dict = {"dry_run": dry_run, "ran_at": datetime.now(timezone.utc).isoformat()}

    def rule(name: str, days: int, model, *where, delete_rows: bool = True):
        if days <= 0:
            res[name] = 0
            return
        n = _count(db, model, *where)
        if n and not dry_run and delete_rows:
            if name == "audit_logs":      # v4.3: the DB trigger only lets THIS retention delete audit rows (transaction-local flag)
                db.execute(text("select set_config('tantra.allow_audit_purge', 'on', true)"))
            db.execute(delete(model).where(*where).execution_options(synchronize_session=False))
        res[name] = n

    rule("notifications_read", s.retention_notifications_read_days, Notification,
         Notification.is_read.is_(True), Notification.created_at < _cut(max(s.retention_notifications_read_days, 1)))
    rule("notifications_old", s.retention_notifications_all_days, Notification,
         Notification.created_at < _cut(max(s.retention_notifications_all_days, 1)))
    rule("audit_logs", s.retention_audit_days, AuditLog, AuditLog.created_at < _cut(max(s.retention_audit_days, 1)))
    if s.retention_sessions_days > 0:
        cond_old = UserSession.created_at < _cut(s.retention_sessions_days)
        cond_rev = UserSession.revoked_at.is_not(None) & (UserSession.revoked_at < _cut(7))
        n = _count(db, UserSession, cond_old | cond_rev)
        if n and not dry_run:
            db.execute(delete(UserSession).where(cond_old | cond_rev).execution_options(synchronize_session=False))
        res["sessions"] = n
    else:
        res["sessions"] = 0

    # ---- Excel imports
    files = 0
    removed_imports = 0
    if s.retention_excel_days > 0:
        stale = list(db.scalars(select(ExcelImportSession).where(
            ExcelImportSession.status.notin_(("applied",)), ExcelImportSession.created_at < _cut(s.retention_excel_days))))
        removed_imports = len(stale)
        if not dry_run:
            for x in stale:
                files += _rm_file(x.stored_path)
                db.delete(x)
            db.flush()
        else:
            files += sum(1 for x in stale if x.stored_path and Path(x.stored_path).is_file())
    compacted = 0
    if s.retention_excel_applied_days > 0:
        latest = dict(db.execute(select(ExcelImportSession.order_number, func.max(ExcelImportSession.id))
                                 .where(ExcelImportSession.status == "applied").group_by(ExcelImportSession.order_number)).all())
        old = [x for x in db.scalars(select(ExcelImportSession).where(
            ExcelImportSession.status == "applied", ExcelImportSession.created_at < _cut(s.retention_excel_applied_days)))
            if latest.get(x.order_number) != x.id and (x.rows or x.stored_path)]
        compacted = len(old)
        if not dry_run:
            for x in old:
                files += _rm_file(x.stored_path)
                x.stored_path = ""
                x.rows = []
                db.execute(delete(ExcelImportChange).where(ExcelImportChange.session_id == x.id))
    res["excel_imports_removed"], res["excel_imports_compacted"] = removed_imports, compacted

    # ---- orphan upload files
    orphans = 0
    if s.retention_orphan_file_days > 0:
        db.flush()
        base = Path(s.storage_dir)
        known_att = {n for (n,) in db.execute(select(Attachment.stored_name))}
        known_xl = {Path(p).name for (p,) in db.execute(select(ExcelImportSession.stored_path)) if p}
        limit = _cut(s.retention_orphan_file_days).timestamp()
        for sub, known in (("attachments", known_att), ("excel_imports", known_xl)):
            d = base / sub
            if not d.is_dir():
                continue
            for f in d.iterdir():
                if f.is_file() and f.name not in known and f.stat().st_mtime < limit:
                    orphans += 1
                    if not dry_run:
                        _rm_file(f)
    res["files_deleted"] = files + (0 if dry_run else orphans)
    res["orphan_files"] = orphans

    # ---- old backups
    pruned = 0
    bdir = Path(s.storage_dir) / "backups"
    if s.retention_backups_keep > 0 and bdir.is_dir():
        from app.services.storage_guardian import verify_backup   # local import: avoids a cycle
        zips = sorted(bdir.glob("tantra_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
        kept, extra = zips[:s.retention_backups_keep], zips[s.retention_backups_keep:]
        # The only valid backup is never deleted: if none of the kept ones verifies, keep the newest verified older one too.
        if extra and not any(verify_backup(k, deep=False)["ok"] for k in kept):
            rescue = next((z for z in extra if verify_backup(z, deep=False)["ok"]), None)
            extra = [z for z in extra if z is not rescue]
            res["backup_prune_warning"] = "none of the newest backups verified; an older valid backup was kept"
        for z in extra:
            pruned += 1
            if not dry_run:
                _rm_file(z)
    res["backups_pruned"] = pruned
    res["total_rows"] = sum(int(res[k]) for k in ("notifications_read", "notifications_old", "audit_logs", "sessions",
                                                  "excel_imports_removed", "excel_imports_compacted"))
    if not dry_run:
        set_setting(db, LAST_RUN, res["ran_at"])
        set_setting(db, LAST_RESULT, ", ".join(f"{k}={v}" for k, v in res.items() if k not in ("dry_run", "ran_at"))[:480])
    return res


def vacuum() -> None:
    """VACUUM cannot run inside a transaction, hence the AUTOCOMMIT connection. Best effort."""
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            for t in VACUUM_TABLES:
                c.execute(text(f"VACUUM (ANALYZE) {t}"))
    except Exception:
        log.exception("vacuum failed (clean-up itself succeeded)")


def run_and_commit(dry_run: bool = False) -> dict:
    with SessionLocal() as db:
        res = run_cleanup(db, dry_run)
        db.commit()
    if not dry_run:
        vacuum()
    log.info("retention %s: %s", "dry-run" if dry_run else "done", res)
    return res


def due(db: Session) -> bool:
    s = get_settings()
    if not s.retention_enabled:
        return False
    last = get_setting(db, LAST_RUN, "")
    if not last:
        return True
    try:
        return datetime.now(timezone.utc) - datetime.fromisoformat(last) >= timedelta(days=max(s.retention_interval_days, 1))
    except ValueError:
        return True


def run_if_due() -> dict | None:
    with SessionLocal() as db:
        if not due(db):
            return None
    return run_and_commit()


def status(db: Session) -> dict:
    s = get_settings()
    sizes = db.execute(text(
        "select relname, pg_total_relation_size(c.oid) from pg_class c join pg_namespace n on n.oid=c.relnamespace "
        "where n.nspname='public' and c.relkind='r' order by 2 desc limit 8")).all()
    db_size = db.scalar(text("select pg_database_size(current_database())"))
    folder = sum(f.stat().st_size for f in Path(s.storage_dir).rglob("*") if f.is_file()) if Path(s.storage_dir).is_dir() else 0
    return {"enabled": s.retention_enabled, "interval_days": s.retention_interval_days,
            "last_run": get_setting(db, LAST_RUN, "") or None, "last_result": get_setting(db, LAST_RESULT, ""),
            "next_due": due(db),
            "policy": {"notifications_read_days": s.retention_notifications_read_days,
                       "notifications_all_days": s.retention_notifications_all_days, "audit_days": s.retention_audit_days,
                       "sessions_days": s.retention_sessions_days, "excel_days": s.retention_excel_days,
                       "excel_applied_days": s.retention_excel_applied_days, "orphan_file_days": s.retention_orphan_file_days,
                       "backups_keep": s.retention_backups_keep},
            "database_bytes": int(db_size or 0), "storage_folder_bytes": int(folder),
            "largest_tables": [{"table": r, "bytes": int(b)} for r, b in sizes]}
