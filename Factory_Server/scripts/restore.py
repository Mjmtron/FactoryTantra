"""Restore a backup zip made by scripts.backup.  DESTRUCTIVE: replaces current data.
    python -m scripts.restore storage/backups/tantra_20261110_020000.zip --yes
A safety backup of the CURRENT data is taken first (named tantra_prerestore_*.zip). Stop the server before restoring."""
import argparse
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from sqlalchemy.engine import make_url
from app.core.config import get_settings
from scripts.backup import make_backup, pg_env


def restore(zip_path: Path, safety_backup: bool = True):
    s = get_settings()
    url = make_url(s.database_url)
    if not zip_path.exists():
        sys.exit(f"Backup file not found: {zip_path}")
    if not shutil.which("pg_restore"):
        sys.exit("pg_restore not found on PATH. Install PostgreSQL client tools.")
    with zipfile.ZipFile(zip_path) as z:
        if "db.dump" not in z.namelist():
            sys.exit("This zip is not a Factory Tantra backup (db.dump missing).")
        if safety_backup:
            pre = make_backup()
            pre.rename(pre.with_name(pre.name.replace("tantra_", "tantra_prerestore_", 1)))
            print(f"Safety backup of current data saved: {pre.with_name(pre.name.replace('tantra_', 'tantra_prerestore_', 1))}")
        env, conn = pg_env(url)
        with tempfile.TemporaryDirectory() as tmp:
            z.extract("db.dump", tmp)
            r = subprocess.run(["pg_restore", *conn, "-d", url.database, "--clean", "--if-exists", "--no-owner",
                                "--single-transaction", str(Path(tmp) / "db.dump")], env=env, capture_output=True, text=True)
            if r.returncode != 0:
                sys.exit(f"pg_restore failed (database left unchanged because it runs in one transaction):\n{r.stderr.strip()}")
        att = Path(s.storage_dir) / "attachments"
        if att.exists():
            shutil.rmtree(att)
        att.mkdir(parents=True, exist_ok=True)
        for name in z.namelist():
            if name.startswith("attachments/") and not name.endswith("/"):
                dest = (att / name[len("attachments/"):]).resolve()
                if att.resolve() not in dest.parents:   # zip-slip guard
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(name))
    print("Restore complete. Start the server again.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("zip", type=Path)
    ap.add_argument("--yes", action="store_true", help="confirm that current data will be replaced")
    ap.add_argument("--no-safety-backup", action="store_true")
    a = ap.parse_args()
    if not a.yes:
        sys.exit("Refusing to restore without --yes (this replaces ALL current data).")
    restore(a.zip, not a.no_safety_backup)
