"""Show which accounts exist (username, name, role, active). Never shows passwords or hashes.
    python -m scripts.list_users
Forgot a password?   python -m scripts.reset_password --username <name>"""
from sqlalchemy import select
from app.core.db import SessionLocal
from app.models import User


def main():
    with SessionLocal() as db:
        rows = db.scalars(select(User).order_by(User.id)).all()
        if not rows:
            print("No accounts yet. Create the owner:  python -m scripts.create_owner --username owner --full-name \"Factory Owner\"")
        for u in rows:
            print(f"{u.username:20s} {u.full_name:25s} role={u.role.name:9s} {'active' if u.is_active else 'DEACTIVATED'}")


if __name__ == "__main__":
    main()
