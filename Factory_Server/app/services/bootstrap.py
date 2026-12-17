"""Idempotent seeding of *system defaults* (roles, permissions, default processes, categories, achievements).
These are editable configuration rows, not hard-coded behaviour. Sample/demo data lives in /seed instead."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.permissions import ALL_PERMISSIONS, DEFAULT_ROLES
from app.models import Achievement, InventoryCategory, Permission, Process, Role

DEFAULT_PROCESSES = [
    # name, requires_machine, consumes_material, complexity, is_final
    ("Designing", False, False, 3, False), ("Nesting", False, False, 2, False),
    ("Programming", False, False, 2, False), ("Laser Cutting", True, True, 3, False),
    ("Bending", True, False, 2, False), ("Buffing", False, False, 1, False),
    ("Cleaning", False, False, 1, False), ("Packaging", False, False, 1, False),
    ("Dispatching", False, False, 1, True),
]
OPTIONAL_PROCESSES = ["Bending", "Cleaning"]
DEFAULT_CATEGORIES = [("Sheets", True), ("Consumables", False), ("Welding Materials", False), ("Gas", False),
                      ("Hardware", False), ("Machine Accessories", False), ("Packaging Materials", False)]
DEFAULT_ACHIEVEMENTS = [
    ("first_task", "First Task", "Completed your first task step", 25),
    ("streak_5", "On a Roll", "5-day production streak", 50),
    ("zero_reject_day", "Clean Run", "A day with output and zero rejects", 40),
    ("hundred_pieces", "Century", "100 pieces completed", 100),
]


def seed_defaults(db: Session) -> None:
    perms = {p.code: p for p in db.scalars(select(Permission))}
    for code, desc in ALL_PERMISSIONS.items():
        if code not in perms:
            perms[code] = Permission(code=code, description=desc)
            db.add(perms[code])
    db.flush()
    existing = {r.name: r for r in db.scalars(select(Role))}
    for name, (rank, codes) in DEFAULT_ROLES.items():
        if name not in existing:  # never overwrite grants the owner customised
            db.add(Role(name=name, rank=rank, is_system=True, permissions=[perms[c] for c in sorted(codes)]))
    if not db.scalar(select(Process).limit(1)):
        for i, (n, mach, cons, cx, fin) in enumerate(DEFAULT_PROCESSES, start=1):
            db.add(Process(name=n, default_sequence=i * 10, requires_machine=mach, consumes_material=cons,
                           complexity=cx, is_final=fin, is_optional=n in OPTIONAL_PROCESSES,
                           is_default=n not in OPTIONAL_PROCESSES))
    have = {c.name for c in db.scalars(select(InventoryCategory))}
    for n, sheets in DEFAULT_CATEGORIES:
        if n not in have:
            db.add(InventoryCategory(name=n, tracks_sheets=sheets))
    have = {a.code for a in db.scalars(select(Achievement))}
    for code, title, desc, xp in DEFAULT_ACHIEVEMENTS:
        if code not in have:
            db.add(Achievement(code=code, title=title, description=desc, xp_reward=xp))
    db.flush()
