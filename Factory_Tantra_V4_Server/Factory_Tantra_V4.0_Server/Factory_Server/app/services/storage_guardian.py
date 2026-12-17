"""Factory Tantra Storage Guardian (v3.0).

Layered on top of services/retention.py (weekly DB-row clean-up). Adds: configurable temp/log/cache clean-up with
per-file safety checks and a stored report, a storage dashboard (sizes, largest files, duplicates, growth, capacity),
backup verification / mirroring / restore test, PostgreSQL health + maintenance, and reversible order archiving.

Hard rules: never deletes anything outside storage/{tmp,uploads_tmp,cache,logs}; never follows symlinks; never deletes a
file a database row refers to; protected data (production, ledgers, quality, drawings, financial, audit by default,
backups) has no deletion path here at all; when anything is uncertain the file is skipped and a warning is recorded."""
import logging
import os
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.models import (Attachment, AuditLog, CleanupRun, DrawingFile, ExcelImportSession, Order, StorageSnapshot, User)
from app.services import retention
from app.services.audit import audit
from app.services.settings import get_setting, set_setting

log = logging.getLogger("tantra.storage")
SUBDIRS = {"temp": "tmp", "upload_fragments": "uploads_tmp", "cache": "cache", "logs": "logs"}
CFG_KEYS = {"tmp_hours": "sg_tmp_hours", "failed_upload_days": "sg_failed_upload_days", "debug_log_days": "sg_debug_log_days",
            "cache_max_mb": "sg_cache_max_mb", "require_backup_hours": "sg_require_backup_hours",
            "warn_disk_pct": "sg_warn_disk_pct", "warn_db_gb": "sg_warn_db_gb", "warn_total_gb": "sg_warn_total_gb"}
LAST_CLEANUP = "sg.last_cleanup"
SNAP_EVERY_HOURS = 6
REPORT_LIST_CAP = 200


def _now():
    return datetime.now(timezone.utc)


def base() -> Path:
    return Path(get_settings().storage_dir)


# ------------------------------------------------------------------ configuration
def get_cfg(db: Session) -> dict:
    s = get_settings()
    out = {}
    for k, attr in CFG_KEYS.items():
        raw = get_setting(db, f"sg.{k}", "")
        out[k] = int(raw) if raw.lstrip("-").isdigit() else int(getattr(s, attr))
    out["backup_secondary_dir"] = get_setting(db, "sg.backup_secondary_dir", "") or s.backup_secondary_dir
    return out


def set_cfg(db: Session, user: User, values: dict) -> dict:
    bad = [k for k in values if k not in CFG_KEYS and k != "backup_secondary_dir"]
    if bad:
        raise ValueError(f"Unknown setting(s): {', '.join(bad)}")
    for k, v in values.items():
        if k == "backup_secondary_dir":
            v = str(v).strip()
            if v and not Path(v).is_dir():
                raise ValueError("Secondary backup folder does not exist on the server")
        else:
            if not isinstance(v, int) or isinstance(v, bool) or v < 0 or v > 100000:
                raise ValueError(f"{k} must be a whole number between 0 and 100000")
            if k == "warn_disk_pct" and not 1 <= v <= 99:
                raise ValueError("warn_disk_pct must be 1-99")
        set_setting(db, f"sg.{k}", str(v))
    audit(db, user, "storage.config", "storage", 0, values)
    return get_cfg(db)


# ------------------------------------------------------------------ safe file clean-up
def _referenced_names(db: Session) -> set[str]:
    names = {n for (n,) in db.execute(select(Attachment.stored_name))}
    names |= {Path(p).name for (p,) in db.execute(select(ExcelImportSession.stored_path)) if p}
    return names


def _safe(path: Path, sub: str, referenced: set[str]) -> str | None:
    """None if the file may be deleted, else the reason it must not be."""
    root = (base() / sub).resolve()
    try:
        if path.is_symlink():
            return "symbolic link"
        rp = path.resolve()
        if not rp.is_relative_to(root):
            return "outside its clean-up folder"
        if not rp.is_file():
            return "not a regular file"
        if path.name in referenced:
            return "still referenced by a database record"
    except OSError as e:
        return f"unreadable ({e.__class__.__name__})"
    return None


def _scan_dir(sub: str):
    d = base() / sub
    if not d.is_dir():
        return
    for root, dirs, files in os.walk(d, followlinks=False):
        for f in files:
            yield Path(root) / f


def plan_file_cleanup(db: Session, cfg: dict) -> tuple[list[dict], list[str]]:
    """Exact targets with the rule that selected them. Cache is evicted oldest-first only beyond its size cap."""
    targets, warnings = [], []
    now = _now().timestamp()
    rules = (("temp", "tmp", cfg["tmp_hours"] * 3600), ("upload_fragments", "uploads_tmp", cfg["failed_upload_days"] * 86400),
             ("logs", "logs", cfg["debug_log_days"] * 86400))
    for cat, sub, max_age in rules:
        if max_age <= 0:
            continue
        for f in _scan_dir(sub):
            try:
                st = f.stat()
            except OSError:
                continue
            if now - st.st_mtime > max_age:
                targets.append({"category": cat, "sub": sub, "path": f, "bytes": st.st_size, "rule": f"older than {max_age // 3600} h"})
    cap = cfg["cache_max_mb"] * 1024 * 1024
    if cap > 0:
        files = []
        for f in _scan_dir("cache"):
            try:
                st = f.stat()
                files.append((max(st.st_atime, st.st_mtime), f, st.st_size))
            except OSError:
                continue
        total = sum(x[2] for x in files)
        for _, f, size in sorted(files, key=lambda x: x[0]):
            if total <= cap:
                break
            targets.append({"category": "cache", "sub": "cache", "path": f, "bytes": size,
                            "rule": f"cache over {cfg['cache_max_mb']} MB (evicting oldest)"})
            total -= size
    return targets, warnings


def run_cleanup(db: Session, user: User | None = None, dry_run: bool = True) -> dict:
    cfg = get_cfg(db)
    started = _now()
    warnings: list[str] = []
    report: dict = {"dry_run": dry_run}
    referenced = _referenced_names(db)
    targets, w = plan_file_cleanup(db, cfg)
    warnings += w
    deleted, freed, skipped, listing = 0, 0, 0, []
    for t in targets:
        reason = _safe(t["path"], t["sub"], referenced)
        entry = {"category": t["category"], "file": t["path"].relative_to(base()).as_posix() if t["path"].is_relative_to(base()) else t["path"].name,
                 "bytes": t["bytes"], "rule": t["rule"]}
        if reason:
            skipped += 1
            warnings.append(f"Skipped {entry['file']}: {reason}")
            entry["action"] = f"skipped: {reason}"
        elif dry_run:
            entry["action"] = "would delete"
            freed += t["bytes"]
            deleted += 1
        else:
            try:
                t["path"].unlink()
                entry["action"] = "deleted"
                freed += t["bytes"]
                deleted += 1
            except OSError as e:
                skipped += 1
                entry["action"] = f"failed: {e.__class__.__name__}"
                warnings.append(f"Could not delete {entry['file']}: {e.__class__.__name__}")
        if len(listing) < REPORT_LIST_CAP:
            listing.append(entry)
    report.update(files_considered=len(targets), files_deleted=deleted, files_skipped=skipped, files=listing)

    # --- database-row clean-up (existing retention rules). Needs a verified recent backup unless switched off.
    need = cfg["require_backup_hours"]
    s = get_settings()
    row_rules_active = any(v > 0 for v in (s.retention_notifications_read_days, s.retention_notifications_all_days,
                                           s.retention_audit_days, s.retention_sessions_days, s.retention_excel_days,
                                           s.retention_excel_applied_days))
    db_ok = True
    if row_rules_active and not dry_run and need > 0:
        okb = latest_verified_backup(db, within_hours=need)
        if not okb:
            db_ok = False
            warnings.append(f"Database-row clean-up skipped: no verified backup newer than {need} h. Run a backup first.")
    if db_ok:
        report["database_rows"] = retention.run_cleanup(db, dry_run)
    else:
        report["database_rows"] = {"skipped": True}
    report["bytes_freed"] = freed
    run = CleanupRun(started_at=started, dry_run=dry_run, triggered_by=user.id if user else None, report=_jsonable(report),
                     warnings=warnings[:100], bytes_freed=freed)
    db.add(run)
    db.flush()
    if not dry_run:
        set_setting(db, LAST_CLEANUP, _now().isoformat())
    audit(db, user, "storage.cleanup", "cleanup_run", run.id, {"dry_run": dry_run, "files_deleted": deleted, "bytes": freed,
                                                              "warnings": len(warnings)})
    return {"run_id": run.id, "dry_run": dry_run, "files_deleted": deleted, "files_skipped": skipped, "bytes_freed": freed,
            "warnings": warnings, "report": report}


def _jsonable(o):
    import json
    return json.loads(json.dumps(o, default=str))


# ------------------------------------------------------------------ sizes / dashboard
def _dir_bytes(sub: str) -> int:
    return sum(f.stat().st_size for f in _scan_dir(sub) if f.exists())


def compute_usage(db: Session) -> dict:
    db_total = int(db.scalar(text("select pg_database_size(current_database())")) or 0)
    idx = int(db.scalar(text("select coalesce(sum(pg_indexes_size(c.oid)),0) from pg_class c join pg_namespace n on n.oid=c.relnamespace "
                             "where n.nspname='public' and c.relkind='r'")) or 0)
    drawings = int(db.scalar(select(func.coalesce(func.sum(DrawingFile.size_bytes), 0)).where(DrawingFile.status == "active")) or 0)
    photos = int(db.scalar(select(func.coalesce(func.sum(Attachment.size_bytes), 0)).where(Attachment.content_type.ilike("image/%"))) or 0)
    att_all = int(db.scalar(select(func.coalesce(func.sum(Attachment.size_bytes), 0))) or 0)
    backups = _dir_bytes("backups")
    u = {"database_bytes": db_total, "index_bytes": idx, "drawing_storage_bytes": drawings, "photograph_bytes": photos,
         "attachment_bytes": max(att_all - photos, 0), "log_bytes": _dir_bytes("logs"),
         "temporary_bytes": _dir_bytes("tmp") + _dir_bytes("uploads_tmp") + _dir_bytes("cache"), "backup_bytes": backups}
    u["total_bytes"] = (u["database_bytes"] + u["drawing_storage_bytes"] + u["photograph_bytes"] + u["attachment_bytes"]
                        + u["log_bytes"] + u["temporary_bytes"] + u["backup_bytes"])
    return u


def take_snapshot(db: Session) -> StorageSnapshot:
    u = compute_usage(db)
    snap = StorageSnapshot(total_bytes=u["total_bytes"], detail=u)
    db.add(snap)
    db.flush()
    return snap


def growth(db: Session, days: int = 30) -> dict:
    since = _now() - timedelta(days=days)
    snaps = db.scalars(select(StorageSnapshot).where(StorageSnapshot.taken_at >= since).order_by(StorageSnapshot.taken_at)).all()
    if len(snaps) < 2:
        return {"bytes_per_day": None, "samples": len(snaps), "note": "Needs at least two snapshots (taken every 6 hours and on each clean-up)"}
    span = (snaps[-1].taken_at - snaps[0].taken_at).total_seconds() / 86400
    if span < 1 / 24:
        return {"bytes_per_day": None, "samples": len(snaps), "note": "Snapshots too close together to estimate a rate"}
    return {"bytes_per_day": int((snaps[-1].total_bytes - snaps[0].total_bytes) / span), "samples": len(snaps), "span_days": round(span, 2)}


def largest_files(db: Session, n: int = 10) -> list[dict]:
    rows = []
    for a in db.scalars(select(Attachment).order_by(Attachment.size_bytes.desc()).limit(n)):
        rows.append({"kind": "attachment", "name": a.filename, "bytes": int(a.size_bytes)})
    for d in db.scalars(select(DrawingFile).where(DrawingFile.status == "active").order_by(DrawingFile.size_bytes.desc()).limit(n)):
        rows.append({"kind": "drawing", "name": d.filename, "bytes": int(d.size_bytes)})
    for sub in ("backups",):
        for f in sorted((x for x in _scan_dir(sub) if not x.name.startswith(".")), key=lambda p: p.stat().st_size, reverse=True)[:n]:
            rows.append({"kind": sub[:-1], "name": f.name, "bytes": f.stat().st_size})
    return sorted(rows, key=lambda r: -r["bytes"])[:n]


def duplicates(db: Session, hash_attachments: bool = True, max_files: int = 2000) -> dict:
    """Identical PDFs (by SHA-256 already stored by the Drawing Vault) and identical attachments (hashed here).
    Report only: nothing is deleted or merged automatically."""
    import hashlib
    groups = []
    for sha, cnt, size in db.execute(select(DrawingFile.sha256, func.count(), func.max(DrawingFile.size_bytes))
                                     .where(DrawingFile.status == "active").group_by(DrawingFile.sha256).having(func.count() > 1)):
        names = [r.filename for r in db.scalars(select(DrawingFile).where(DrawingFile.sha256 == sha, DrawingFile.status == "active").limit(10))]
        groups.append({"kind": "drawing", "sha256": sha, "copies": int(cnt), "bytes_each": int(size), "files": names,
                       "reclaimable_bytes": int(size) * (int(cnt) - 1)})
    hashed = 0
    if hash_attachments:
        seen: dict[str, list] = {}
        adir = base() / "attachments"
        for a in db.scalars(select(Attachment).limit(max_files)):
            p = adir / a.stored_name
            if not p.is_file() or p.stat().st_size > 50 * 1024 * 1024:
                continue
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            hashed += 1
            seen.setdefault(h, []).append(a)
        for h, items in seen.items():
            if len(items) > 1:
                groups.append({"kind": "attachment", "sha256": h, "copies": len(items), "bytes_each": int(items[0].size_bytes),
                               "files": [i.filename for i in items][:10], "reclaimable_bytes": int(items[0].size_bytes) * (len(items) - 1)})
    return {"groups": groups, "duplicate_groups": len(groups), "reclaimable_bytes": sum(g["reclaimable_bytes"] for g in groups),
            "attachments_hashed": hashed, "note": "Report only. Originals are never deleted automatically."}


def dashboard(db: Session) -> dict:
    cfg = get_cfg(db)
    u = compute_usage(db)
    disk = shutil.disk_usage(base() if base().exists() else Path("."))
    used_pct = round(100 * (disk.total - disk.free) / disk.total, 1)
    g = growth(db)
    days_left = int(disk.free / g["bytes_per_day"]) if g.get("bytes_per_day") and g["bytes_per_day"] > 0 else None
    warnings = []
    if used_pct >= cfg["warn_disk_pct"]:
        warnings.append(f"Disk is {used_pct}% full (threshold {cfg['warn_disk_pct']}%)")
    if cfg["warn_db_gb"] and u["database_bytes"] >= cfg["warn_db_gb"] * 1024 ** 3:
        warnings.append(f"Database is larger than {cfg['warn_db_gb']} GB")
    if cfg["warn_total_gb"] and u["total_bytes"] >= cfg["warn_total_gb"] * 1024 ** 3:
        warnings.append(f"Total Factory Tantra storage exceeds {cfg['warn_total_gb']} GB")
    bk = backup_overview(db, cfg)
    warnings += bk["warnings"]
    last = get_setting(db, LAST_CLEANUP, "") or None
    interval = max(get_settings().retention_interval_days, 1)
    next_c = None
    if last and get_settings().retention_enabled:
        next_c = (datetime.fromisoformat(last) + timedelta(days=interval)).isoformat()
    return {**u, "largest_files": largest_files(db), "duplicates": {k: v for k, v in duplicates(db, hash_attachments=False).items() if k != "groups"},
            "growth": g, "last_cleanup": last, "next_scheduled_cleanup": next_c or ("due now" if get_settings().retention_enabled else None),
            "disk": {"total_bytes": disk.total, "free_bytes": disk.free, "used_pct": used_pct},
            "estimated_days_until_disk_full": days_left,
            "capacity_note": None if days_left is not None else "Capacity estimate needs growth history (at least two snapshots).",
            "thresholds": cfg, "warnings": warnings, "backups": bk}


# ------------------------------------------------------------------ backups
def verify_backup(path: Path, deep: bool = True) -> dict:
    """Valid = readable zip, no corrupt member, contains db.dump + MANIFEST.txt and, when pg_restore exists, a dump whose
    table of contents pg_restore can list."""
    res = {"name": path.name, "ok": False, "problems": [], "bytes": 0, "created": None, "deep_checked": False}
    try:
        st = path.stat()
        res["bytes"], res["created"] = st.st_size, datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat()
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            if bad:
                res["problems"].append(f"corrupt member {bad}")
            names = set(z.namelist())
            for need in ("db.dump", "MANIFEST.txt"):
                if need not in names:
                    res["problems"].append(f"missing {need}")
            if deep and not res["problems"] and shutil.which("pg_restore"):
                with tempfile.TemporaryDirectory() as tmp:
                    z.extract("db.dump", tmp)
                    r = subprocess.run(["pg_restore", "--list", str(Path(tmp) / "db.dump")], capture_output=True, text=True)
                    res["deep_checked"] = True
                    if r.returncode != 0:
                        res["problems"].append("pg_restore cannot read the database dump")
    except (OSError, zipfile.BadZipFile) as e:
        res["problems"].append(f"unreadable: {e.__class__.__name__}")
    res["ok"] = not res["problems"]
    return res


def backup_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted((f for f in directory.glob("tantra_*.zip") if f.is_file()), key=lambda f: f.stat().st_mtime, reverse=True)


def latest_verified_backup(db: Session, within_hours: int | None = None) -> dict | None:
    cfg = get_cfg(db)
    dirs = [base() / "backups"] + ([Path(cfg["backup_secondary_dir"])] if cfg["backup_secondary_dir"] else [])
    for d in dirs:
        for f in backup_files(d)[:3]:
            if within_hours and (_now().timestamp() - f.stat().st_mtime) > within_hours * 3600:
                break
            v = verify_backup(f)
            if v["ok"]:
                return v
    return None


def _same_device(a: Path, b: Path) -> bool:
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def backup_overview(db: Session, cfg: dict | None = None) -> dict:
    cfg = cfg or get_cfg(db)
    prim = base() / "backups"
    sec = Path(cfg["backup_secondary_dir"]) if cfg["backup_secondary_dir"] else None
    warnings = []
    items = []
    for i, f in enumerate(backup_files(prim)[:10]):
        items.append({**verify_backup(f, deep=(i == 0)), "location": "primary"})
    if sec:
        for i, f in enumerate(backup_files(sec)[:10]):
            items.append({**verify_backup(f, deep=(i == 0)), "location": "secondary"})
    if not backup_files(prim) and not (sec and backup_files(sec)):
        warnings.append("No backups exist yet")
    if not sec:
        warnings.append("No separate backup location configured: backups exist only next to the database storage")
    elif prim.exists() and _same_device(prim, sec):
        warnings.append("The secondary backup folder is on the same drive as the primary one")
    elif not backup_files(sec) and backup_files(prim):
        warnings.append("Secondary backup folder is empty: mirror the latest backup")
    if items and not any(i["ok"] for i in items):
        warnings.append("No backup passed verification")
    return {"primary_dir": str(prim), "secondary_dir": str(sec) if sec else None, "backups": items, "warnings": warnings,
            "last_valid": next((i for i in items if i["ok"]), None)}


def _backup_path(db: Session, name: str, location: str = "primary") -> Path:
    if "/" in name or "\\" in name or not (name.startswith("tantra_") and name.endswith(".zip")):
        raise ValueError("Invalid backup name")
    cfg = get_cfg(db)
    d = base() / "backups" if location == "primary" else Path(cfg["backup_secondary_dir"] or "")
    p = d / name
    if not p.is_file():
        raise FileNotFoundError("Backup not found")
    return p


def mirror_backup(db: Session, user: User, name: str) -> dict:
    cfg = get_cfg(db)
    if not cfg["backup_secondary_dir"]:
        raise ValueError("Set backup_secondary_dir first")
    src = _backup_path(db, name)
    v = verify_backup(src)
    if not v["ok"]:
        raise ValueError("Source backup failed verification; not mirrored")
    dst = Path(cfg["backup_secondary_dir"]) / src.name
    tmp = dst.with_suffix(".part")
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)
    v2 = verify_backup(dst)
    audit(db, user, "storage.backup_mirror", "backup", 0, {"name": name, "ok": v2["ok"]})
    return {"mirrored": v2["ok"], "verification": v2}


def restore_test(db: Session, user: User, name: str, location: str = "primary") -> dict:
    """Restores the backup into a throw-away database, checks it, drops it. The live database is never touched."""
    if not shutil.which("pg_restore"):
        raise RuntimeError("pg_restore not found on PATH")
    src = _backup_path(db, name, location)
    url = make_url(get_settings().database_url)
    test_db = f"tantra_restore_test_{int(_now().timestamp())}"
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = url.password
    conn = ["-h", url.host or "localhost", "-p", str(url.port or 5432), "-U", url.username]
    out = {"backup": name, "database": test_db, "ok": False, "tables": 0, "users": None, "alembic_version": None, "problems": []}
    admin_url = url.set(database="postgres")
    from sqlalchemy import create_engine
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{test_db}"'))
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(src) as z:
            z.extract("db.dump", tmp)
            r = subprocess.run(["pg_restore", *conn, "-d", test_db, "--no-owner", str(Path(tmp) / "db.dump")], env=env,
                               capture_output=True, text=True)
            if r.returncode not in (0, 1):      # 1 = warnings only
                out["problems"].append(r.stderr.strip()[:300])
        te = create_engine(url.set(database=test_db))
        with te.connect() as c:
            out["tables"] = c.execute(text("select count(*) from information_schema.tables where table_schema='public'")).scalar()
            out["alembic_version"] = c.execute(text("select version_num from alembic_version")).scalar()
            out["users"] = c.execute(text("select count(*) from users")).scalar()
        te.dispose()
        out["ok"] = not out["problems"] and out["tables"] > 0 and out["alembic_version"] is not None
    except Exception as e:
        out["problems"].append(f"{e.__class__.__name__}: {str(e)[:200]}")
    finally:
        try:
            with admin.connect() as c:
                c.execute(text(f'DROP DATABASE IF EXISTS "{test_db}" WITH (FORCE)'))
        except Exception:
            out["problems"].append("could not drop the temporary restore-test database; drop it manually")
        admin.dispose()
    set_setting(db, "sg.last_restore_test", f"{_now().isoformat()}|{'ok' if out['ok'] else 'FAILED'}|{name}")
    audit(db, user, "storage.restore_test", "backup", 0, {"name": name, "ok": out["ok"]})
    return out


# ------------------------------------------------------------------ PostgreSQL health / maintenance
def db_health(db: Session) -> dict:
    tables = [{"table": r[0], "total_bytes": int(r[1]), "index_bytes": int(r[2]), "live_rows": int(r[3] or 0), "dead_rows": int(r[4] or 0),
               "last_autovacuum": r[5], "last_autoanalyze": r[6]} for r in db.execute(text(
        "select s.relname, pg_total_relation_size(s.relid), pg_indexes_size(s.relid), s.n_live_tup, s.n_dead_tup, "
        "s.last_autovacuum, s.last_autoanalyze from pg_stat_user_tables s order by 2 desc limit 15"))]
    unused = [{"index": r[0], "table": r[1], "bytes": int(r[2])} for r in db.execute(text(
        "select indexrelname, relname, pg_relation_size(indexrelid) from pg_stat_user_indexes "
        "where idx_scan = 0 and indexrelname not like '%pkey' and indexrelname not like 'uq_%' order by 3 desc limit 10"))]
    conns = db.execute(text("select count(*), count(*) filter (where state='active') from pg_stat_activity where datname=current_database()")).one()
    stmts = db.scalar(text("select count(*) from pg_extension where extname='pg_stat_statements'"))
    pool = engine.pool
    return {"database_bytes": int(db.scalar(text("select pg_database_size(current_database())")) or 0),
            "autovacuum": db.scalar(text("show autovacuum")), "tables": tables,
            "unused_indexes_review_only": unused, "unused_note": "Index scan counters reset on server restart; review before dropping anything. Nothing is dropped automatically.",
            "connections": {"open": int(conns[0]), "active": int(conns[1]), "pool_size": getattr(pool, "size", lambda: None)(),
                            "pool_note": "SQLAlchemy connection pool (in-process); PgBouncer is not required at factory scale"},
            "query_performance": "pg_stat_statements enabled" if stmts else "pg_stat_statements is not enabled; enable it in postgresql.conf for slow-query statistics"}


def db_maintain(db: Session, user: User) -> dict:
    """VACUUM (ANALYZE) every public table (non-destructive) and report dead rows before/after as verification."""
    def dead():
        with engine.connect() as c:
            return int(c.execute(text("select coalesce(sum(n_dead_tup),0) from pg_stat_user_tables")).scalar() or 0)
    names = [r[0] for r in db.execute(text("select tablename from pg_tables where schemaname='public'"))]
    before, t0 = dead(), _now()
    done, failed = 0, []
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        for n in names:
            try:
                c.execute(text(f'VACUUM (ANALYZE) "{n}"'))
                done += 1
            except Exception as e:
                failed.append(f"{n}: {e.__class__.__name__}")
    import time
    time.sleep(0.6)        # stats collector flush
    after = dead()
    audit(db, user, "storage.db_maintain", "database", 0, {"tables": done, "failed": len(failed)})
    return {"tables_processed": done, "failed": failed, "dead_rows_before": before, "dead_rows_after": after,
            "seconds": round((_now() - t0).total_seconds(), 2)}


# ------------------------------------------------------------------ archiving (reversible flag; nothing moves or is deleted)
def archive_candidates(db: Session, days: int = 180) -> list[dict]:
    cut = _now() - timedelta(days=days)
    rows = db.scalars(select(Order).where(Order.status == "completed", Order.archived_at.is_(None), Order.updated_at < cut)
                      .order_by(Order.updated_at).limit(500)).unique().all()
    return [{"id": o.id, "order_number": o.order_number, "company": o.company.name if o.company else "", "completed_since": o.updated_at}
            for o in rows]


def archive_order(db: Session, user: User, order: Order) -> Order:
    if order.status != "completed":
        raise ValueError("Only completed orders can be archived")
    if order.archived_at:
        return order
    order.archived_at, order.archived_by = _now(), user.id
    audit(db, user, "storage.archive_order", "order", order.id, {"order_number": order.order_number})
    return order


def unarchive_order(db: Session, user: User, order: Order) -> Order:
    order.archived_at = order.archived_by = None
    audit(db, user, "storage.unarchive_order", "order", order.id, {"order_number": order.order_number})
    return order


# ------------------------------------------------------------------ scheduler hook
def scheduled_tick() -> None:
    """Called periodically by the server: snapshot every 6 h; the weekly DB/file clean-up when due (needs a recent verified
    backup for the database part, otherwise only file clean-up runs and a warning is stored)."""
    with SessionLocal() as db:
        last = db.scalar(select(func.max(StorageSnapshot.taken_at)))
        if not last or (_now() - last) > timedelta(hours=SNAP_EVERY_HOURS):
            take_snapshot(db)
        db.commit()
    with SessionLocal() as db:
        if retention.due(db):
            run_cleanup(db, None, dry_run=False)
            take_snapshot(db)
            db.commit()
            retention.vacuum()
