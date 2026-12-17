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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--username", required=True)
    ap.add_argument("--full-name", required=True)
    ap.add_argument("--password", help="for automated installs only; prefer the prompt")
    a = ap.parse_args()
    pw = a.password or getpass.getpass("Owner password (min 8 chars): ")
    if len(pw) < 8:
        sys.exit("Password must be at least 8 characters.")
    with SessionLocal() as db:
        seed_defaults(db)
        if db.scalar(select(User).join(Role).where(Role.name == "owner")):
            sys.exit("An owner account already exists. Use the app to manage users.")
        role = db.scalar(select(Role).where(Role.name == "owner"))
        u = User(username=a.username, password_hash=hash_password(pw), full_name=a.full_name, role_id=role.id)
        u.employee = Employee()
        db.add(u)
        db.commit()
        print(f"Owner '{a.username}' created.")


if __name__ == "__main__":
    main()
