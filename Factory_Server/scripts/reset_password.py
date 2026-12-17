"""Set a new password for any account (run on the server). Also unlocks the account and ends its sessions.
    python -m scripts.reset_password --username owner
The user must change the password at their next login."""
import argparse
import getpass
import sys
from datetime import datetime, timezone
from sqlalchemy import select
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import User, UserSession


def reset(username: str, password: str) -> None:
    if len(password) < 8:
        sys.exit("Password must be at least 8 characters.")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.username == username))
        if not u:
            sys.exit(f"No such user: {username}")
        u.password_hash = hash_password(password)
        u.must_change_password = True
        u.failed_logins, u.locked_until = 0, None
        now = datetime.now(timezone.utc)
        for s in db.scalars(select(UserSession).where(UserSession.user_id == u.id, UserSession.revoked_at.is_(None))):
            s.revoked_at = now
        db.commit()
    print(f"Password for '{username}' changed. They must set a new one at next sign-in.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--username", required=True)
    ap.add_argument("--password", help="prefer the prompt; this flag is for automation")
    a = ap.parse_args()
    reset(a.username, a.password or getpass.getpass("New password (min 8 chars): "))
