"""Rehearse a database upgrade WITHOUT touching the live database.

    python -m scripts.upgrade_rehearsal            # backs up, verifies, restores into a scratch database, upgrades THAT copy
                                                   # to the newest migration, compares row counts, drops the scratch database
    python -m scripts.upgrade_rehearsal --backup storage/backups/tantra_....zip     # rehearse with an existing backup

Run it before every upgrade (guide 59). Exit code 0 only when: the backup verified, the restore worked, the migrations ran
on the copy and no protected table lost a single row."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app.core.config import get_settings
from scripts.backup import make_backup, pg_env
from app.services.storage_guardian import verify_backup

PROTECTED = ["users", "employees", "orders", "components", "component_processes", "production_logs", "xp_transactions",
             "inventory_items", "inventory_transactions", "audit_logs", "production_corrections", "attachments", "machines"]


def counts(engine) -> dict:
    out = {}
    with engine.connect() as c:
        have = {r[0] for r in c.execute(text("select tablename from pg_tables where schemaname='public'"))}
        for t in PROTECTED:
            if t in have:
                out[t] = c.execute(text(f'select count(*) from "{t}"')).scalar()
        out["_revision"] = c.execute(text("select version_num from alembic_version")).scalar() if "alembic_version" in have else None
    return out


def rehearse(backup: Path | None = None) -> dict:
    s = get_settings()
    url = make_url(s.database_url)
    live = create_engine(url)
    before = counts(live)
    report = {"live_before": before, "problems": []}
    if backup is None:
        backup = make_backup(Path(tempfile.mkdtemp(prefix="tantra_rehearsal_")), keep=0)
    v = verify_backup(backup)
    report["backup"] = {"name": backup.name, "verified": v["ok"], "problems": v["problems"]}
    if not v["ok"]:
        report["problems"].append("backup failed verification - nothing else was attempted")
        return report
    scratch = f"tantra_rehearsal_{datetime.now():%Y%m%d%H%M%S}"
    env, conn = pg_env(url)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{scratch}"'))
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(backup) as z:
            z.extract("db.dump", tmp)
            r = subprocess.run(["pg_restore", *conn, "-d", scratch, "--no-owner", str(Path(tmp) / "db.dump")], env=env, capture_output=True, text=True)
            if r.returncode not in (0, 1):
                report["problems"].append("restore failed: " + r.stderr.strip()[:300])
                return report
        copy_url = url.set(database=scratch).render_as_string(hide_password=False)
        e2 = {**os.environ, "ALEMBIC_DATABASE_URL": copy_url, "DATABASE_URL": copy_url}
        up = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=e2, capture_output=True, text=True)
        report["migration_output_tail"] = (up.stdout + up.stderr).strip().splitlines()[-3:]
        if up.returncode != 0:
            report["problems"].append("migrations FAILED on the copy (live database untouched)")
            return report
        scratch_engine = create_engine(url.set(database=scratch))
        after = counts(scratch_engine)
        scratch_engine.dispose()
        report["copy_after_upgrade"] = after
        for t in PROTECTED:
            if t in before and before[t] != after.get(t):
                report["problems"].append(f"row count changed in {t}: {before[t]} -> {after.get(t)}")
    finally:
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{scratch}" WITH (FORCE)'))
        admin.dispose()
        live.dispose()
    report["live_unchanged"] = report["live_before"] == counts(create_engine(url))
    if not report["live_unchanged"]:
        report["problems"].append("live database changed during the rehearsal (someone was working?) - compare manually")
    report["ok"] = not report["problems"]
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup", type=Path)
    a = ap.parse_args()
    if not shutil.which("pg_restore"):
        sys.exit("pg_restore not found on PATH")
    rep = rehearse(a.backup)
    import json
    print(json.dumps(rep, indent=2, default=str))
    print("\nREHEARSAL PASSED - safe to upgrade the live database" if rep.get("ok") else "\nREHEARSAL FAILED - do not upgrade; read the problems above")
    sys.exit(0 if rep.get("ok") else 1)
