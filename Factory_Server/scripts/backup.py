"""Create a backup: one zip containing a PostgreSQL dump + the uploaded files (drawings/attachments).
    python -m scripts.backup                # writes storage/backups/tantra_YYYYmmdd_HHMMSS.zip
    python -m scripts.backup --keep 30      # keep the newest 30 backups (default 14)
Requires pg_dump on PATH (installed with PostgreSQL)."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from sqlalchemy.engine import make_url
from app.core.config import get_settings


def pg_env(url):
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = url.password
    return env, ["-h", url.host or "localhost", "-p", str(url.port or 5432), "-U", url.username]


def make_backup(out_dir: Path | None = None, keep: int = 14) -> Path:
    s = get_settings()
    url = make_url(s.database_url)
    out_dir = out_dir or Path(s.storage_dir) / "backups"
    out_dir.mkdir(parents=True, exist_ok=True)
    if not shutil.which("pg_dump"):
        sys.exit("pg_dump not found on PATH. Install PostgreSQL client tools (see Server Setup Guide).")
    env, conn = pg_env(url)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = out_dir / f"tantra_{stamp}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        dump = Path(tmp) / "db.dump"
        r = subprocess.run(["pg_dump", *conn, "-Fc", "-f", str(dump), url.database], env=env, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"pg_dump failed: {r.stderr.strip()}")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(dump, "db.dump")
            att = Path(s.storage_dir) / "attachments"
            if att.exists():
                for f in att.rglob("*"):
                    if f.is_file():
                        z.write(f, f"attachments/{f.relative_to(att)}")
            z.writestr("MANIFEST.txt", f"Factory Tantra backup\ncreated={datetime.now().isoformat()}\ndatabase={url.database}\n")
    old = sorted(out_dir.glob("tantra_*.zip"))[:-keep] if keep > 0 else []
    for f in old:
        f.unlink()
    return target


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", type=int, default=14)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    print(f"Backup written: {make_backup(a.out, a.keep)}")
