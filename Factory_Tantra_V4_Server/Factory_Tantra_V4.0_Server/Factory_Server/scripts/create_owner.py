"""Create the first owner account (run once after migrations):
    python -m scripts.create_owner --username owner --full-name "Factory Owner"
The password is prompted (never passed on the command line / stored in shell history)."""
import argparse
import getpass
import sys
from sqlalchemy import select
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import Employee, Role, User
from app.services.bootstrap import seed_defaults


def owner_exists() -> bool:
    with SessionLocal() as db:
        return bool(db.scalar(select(User).join(Role).where(Role.name == "owner")))


def create_owner(username: str, full_name: str, password: str) -> str:
    """Create the first owner (also callable from run_server.py). Returns a message; raises ValueError on bad input."""
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if len(username.strip()) < 3:
        raise ValueError("Username must be at least 3 characters.")
    with SessionLocal() as db:
        seed_defaults(db)
        if db.scalar(select(User).join(Role).where(Role.name == "owner")):
            raise ValueError("An owner account already exists. Use the app to manage users.")
        role = db.scalar(select(Role).where(Role.name == "owner"))
        u = User(username=username.strip(), password_hash=hash_password(password), full_name=full_name.strip(), role_id=role.id)
        u.employee = Employee()
        db.add(u)
        db.commit()
    return f"Owner '{username.strip()}' created."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--username", required=True)
    ap.add_argument("--full-name", required=True)
    ap.add_argument("--password", help="for automated installs only; prefer the prompt")
    a = ap.parse_args()
    pw = a.password or getpass.getpass("Owner password (min 8 chars): ")
    try:
        print(create_owner(a.username, a.full_name, pw))
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
