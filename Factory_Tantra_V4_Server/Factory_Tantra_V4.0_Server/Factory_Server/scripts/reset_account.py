"""Server-side account recovery: list accounts, and change the USERNAME, FULL NAME and/or PASSWORD of any account
(typically the owner or an administrator who is locked out or wants to rename the account).

    python -m scripts.reset_account --list
    python -m scripts.reset_account --username owner --set-password
    python -m scripts.reset_account --username owner --new-username boss --full-name "Ravi Kumar" --set-password
    python -m scripts.reset_account --username admin1 --full-name "Anita Sharma"

Changing a password also unlocks the account, ends all of its sessions and forces a new password at next sign-in.
Run it on the factory computer (it talks to the database directly, so it works even if nobody can log in)."""
import argparse
import getpass
import sys
from datetime import datetime, timezone
from sqlalchemy import select
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import Role, User, UserSession


def list_accounts() -> list[dict]:
    with SessionLocal() as db:
        rows = db.execute(select(User.username, User.full_name, Role.name, User.is_active, User.locked_until)
                          .join(Role, Role.id == User.role_id).order_by(Role.rank.desc(), User.username)).all()
    return [{"username": u, "full_name": n, "role": r, "active": a, "locked": bool(lk and lk > datetime.now(timezone.utc))}
            for u, n, r, a, lk in rows]


def update_account(username: str, new_username: str | None = None, full_name: str | None = None,
                   password: str | None = None) -> str:
    """Returns a human-readable summary. Raises SystemExit with a clear message on bad input."""
    if password is not None and len(password) < 8:
        sys.exit("Password must be at least 8 characters.")
    if new_username is not None and len(new_username) < 3:
        sys.exit("New username must be at least 3 characters.")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.username == username))
        if not u:
            sys.exit(f"No such user: {username}. Use --list to see the accounts.")
        done = []
        if new_username and new_username != u.username:
            if db.scalar(select(User).where(User.username == new_username)):
                sys.exit(f"Username '{new_username}' is already taken.")
            u.username = new_username
            done.append(f"username -> {new_username}")
        if full_name:
            u.full_name = full_name
            done.append(f"name -> {full_name}")
        if password is not None:
            u.password_hash = hash_password(password)
            u.must_change_password = True
            u.failed_logins, u.locked_until = 0, None
            now = datetime.now(timezone.utc)
            for s in db.scalars(select(UserSession).where(UserSession.user_id == u.id, UserSession.revoked_at.is_(None))):
                s.revoked_at = now
            done.append("password changed (sessions ended, must change at next sign-in)")
        if not done:
            sys.exit("Nothing to change. Use --new-username, --full-name and/or --set-password.")
        db.commit()
    return f"Account '{username}': " + "; ".join(done)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="show all accounts")
    ap.add_argument("--username", help="account to change")
    ap.add_argument("--new-username")
    ap.add_argument("--full-name")
    ap.add_argument("--set-password", action="store_true", help="prompt for a new password")
    ap.add_argument("--password", help="new password on the command line (automation only; visible in shell history)")
    a = ap.parse_args()
    if a.list:
        for r in list_accounts():
            print(f"{r['username']:<20} {r['role']:<12} {'active' if r['active'] else 'DEACTIVATED':<12} {'LOCKED' if r['locked'] else ''}  {r['full_name']}")
        sys.exit(0)
    if not a.username:
        sys.exit("Give --username (or use --list).")
    pw = a.password if a.password else (getpass.getpass("New password (min 8 chars): ") if a.set_password else None)
    print(update_account(a.username, a.new_username, a.full_name, pw))
