"""Weekly clean-up on demand:  python -m scripts.cleanup [--dry-run]
Removes expired notifications / audit rows / sessions / old Excel import data / orphan files / surplus backups and vacuums.
Never touches production or stock history. The server also runs this by itself once a week."""
import argparse
import json
from app.services import retention

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="only count what would be removed")
    a = ap.parse_args()
    print(json.dumps(retention.run_and_commit(a.dry_run), indent=2))
