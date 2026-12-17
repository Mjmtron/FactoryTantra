"""Idempotent seeding of *system defaults* (roles, permissions, default processes, categories, achievements).
These are editable configuration rows, not hard-coded behaviour. Sample/demo data lives in /seed instead."""
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.permissions import ALL_PERMISSIONS, DEFAULT_ROLES, DEV_PERMISSIONS, OWNER_ONLY_PERMISSIONS
from decimal import Decimal
from app.models import (Achievement, AppSetting, InventoryCategory, Material, MaterialThickness, Permission, Process, Role,
                        SheetSize)

# v2.1 predefined material specifications: (family, grade, display name, density g/cm3, min mm, max mm, common thicknesses).
# The ranges are SPECIFICATION ranges, not a promise that every thickness is stocked; owner/admin configure the real list.
_STD = ["0.5", "0.8", "1", "1.2", "1.5", "2", "2.5", "3", "4", "5", "6", "8", "10", "12", "16", "20", "25"]
DEFAULT_MATERIALS = [
    ("SS", "304", "SS 304", "7.930", "0.1", "20", ["0.5", "0.8", "1", "1.2", "1.5", "2", "2.5", "3", "4", "5", "6", "8", "10", "12", "16", "20"]),
    ("SS", "316", "SS 316", "7.980", "0.1", "20", ["0.5", "0.8", "1", "1.2", "1.5", "2", "3", "4", "5", "6", "8", "10", "12", "16", "20"]),
    ("MS", "Standard", "MS", "7.850", "0.5", "25", _STD),
    ("Aluminium", "Standard", "Aluminium", "2.700", "0.1", "12", ["0.5", "0.8", "1", "1.5", "2", "2.5", "3", "4", "5", "6", "8", "10", "12"]),
    ("Copper", "Standard", "Copper", "8.960", "0.5", "6", ["0.5", "0.8", "1", "1.5", "2", "3", "4", "5", "6"]),
    ("Brass", "Standard", "Brass", "8.500", "0.5", "6", ["0.5", "0.8", "1", "1.5", "2", "3", "4", "5", "6"]),
    ("GI", "Standard", "GI", "7.850", "0.5", "6", ["0.5", "0.8", "1", "1.2", "1.5", "2", "3", "4", "5", "6"]),
]
# Standard sizes in MILLIMETRES (1 ft = 304.8 mm). Custom sizes are always allowed on stock entries.
DEFAULT_SHEET_SIZES = [("4 x 8 ft", "2438.40", "1219.20"), ("5 x 10 ft", "3048.00", "1524.00")]

DEFAULT_PROCESSES = [
    # name, requires_machine, consumes_material, complexity, is_final
    ("Designing", False, False, 3, False), ("Nesting", False, False, 2, False),
    ("Programming", False, False, 2, False), ("Laser Cutting", True, True, 3, False),
    ("Bending", True, False, 2, False), ("Buffing", False, False, 1, False),
    ("Cleaning", False, False, 1, False), ("Packaging", False, False, 1, False),
    ("Dispatching", False, False, 1, True),
]
OPTIONAL_PROCESSES = ["Bending", "Cleaning"]
WORKSPACE_OF = {"Designing": "cad", "Nesting": "cad", "Programming": "cad", "Laser Cutting": "laser", "Bending": "bender",
                "Buffing": "buffer", "Cleaning": "buffer", "Packaging": "packager", "Dispatching": "transporter"}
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
    db.flush()
    # The owner role ALWAYS holds every permission, including ones added in later versions.
    owner = db.scalar(select(Role).where(Role.name == "owner"))
    business = {c for c in perms if c not in DEV_PERMISSIONS}   # V4.0: technical dev.* grants are never automatic for the owner
    if owner is not None and {p.code for p in owner.permissions} != business:
        owner.permissions = [perms[c] for c in sorted(business)]
    # One-time upgrade: permissions introduced after the first release are granted to the default admin role
    # (later changes the owner makes to the admin role are never overwritten).
    if not db.get(AppSetting, "grants_v3"):
        admin = db.scalar(select(Role).where(Role.name == "admin"))
        if admin is not None:
            have = {p.code for p in admin.permissions}
            admin.permissions = list(admin.permissions) + [
                perms[c] for c in ("employees.award", "jobtitles.write", "tasks.auto_assign", "users.delete",
                                   "users.deactivate") if c not in have]
        db.add(AppSetting(key="grants_v3", value="done"))
    # v2.1: self-service task claiming for employees (one-time grant; later owner edits are never overwritten).
    if not db.get(AppSetting, "grants_v4"):
        for rname in ("admin", "employee"):
            r = db.scalar(select(Role).where(Role.name == rname))
            if r is not None and "tasks.claim" not in {p.code for p in r.permissions}:
                r.permissions = list(r.permissions) + [perms["tasks.claim"]]
        db.add(AppSetting(key="grants_v4", value="done"))
    # v2.1: owner/admin may configure materials, grades, thicknesses and sheet sizes (one-time grant for existing installs).
    if not db.get(AppSetting, "grants_v5"):
        r = db.scalar(select(Role).where(Role.name == "admin"))
        if r is not None and "materials.configure" not in {p.code for p in r.permissions}:
            r.permissions = list(r.permissions) + [perms["materials.configure"]]
        db.add(AppSetting(key="grants_v5", value="done"))
    # v2.3: correction / verification / XP-adjust permissions go to admin once; XP configuration stays owner-only.
    if not db.get(AppSetting, "grants_v6"):
        r = db.scalar(select(Role).where(Role.name == "admin"))
        if r is not None:
            have = {p.code for p in r.permissions}
            r.permissions = list(r.permissions) + [perms[c] for c in ("production.correct", "production.verify",
                                                                      "xp.adjust") if c not in have]
        db.add(AppSetting(key="grants_v6", value="done"))
    if not db.get(AppSetting, "grants_v7"):
        r = db.scalar(select(Role).where(Role.name == "admin"))
        if r is not None and "skills.assess" not in {p.code for p in r.permissions}:
            r.permissions = list(r.permissions) + [perms["skills.assess"]]
        db.add(AppSetting(key="grants_v7", value="done"))
    # v3.0: drawing-vault management goes to admin once (owner always has everything).
    if not db.get(AppSetting, "grants_v8"):
        r = db.scalar(select(Role).where(Role.name == "admin"))
        if r is not None and "drawings.manage" not in {p.code for p in r.permissions}:
            r.permissions = list(r.permissions) + [perms["drawings.manage"]]
        db.add(AppSetting(key="grants_v8", value="done"))
    if not db.get(AppSetting, "grants_v9"):
        r = db.scalar(select(Role).where(Role.name == "admin"))
        if r is not None and "storage.manage" not in {p.code for p in r.permissions}:
            r.permissions = list(r.permissions) + [perms["storage.manage"]]
        db.add(AppSetting(key="grants_v9", value="done"))
    if not db.get(AppSetting, "grants_v10"):
        r = db.scalar(select(Role).where(Role.name == "admin"))
        if r is not None:
            have = {p.code for p in r.permissions}
            r.permissions = list(r.permissions) + [perms[c] for c in ("inspection.record", "labels.print") if c not in have]
        db.add(AppSetting(key="grants_v10", value="done"))
    # v4.3: the developer role receives the operational permissions once. Only a role that still holds nothing but dev.* grants
    # (i.e. one the owner never customised) is upgraded; later changes by the owner are never overwritten.
    if not db.get(AppSetting, "grants_v43_developer"):
        r = db.scalar(select(Role).where(Role.name == "developer"))
        if r is not None and all(p.code.startswith("dev.") for p in r.permissions):
            have = {p.code for p in r.permissions}
            r.permissions = list(r.permissions) + [perms[c] for c in sorted(set(perms) - set(DEV_PERMISSIONS) - OWNER_ONLY_PERMISSIONS)
                                                   if c not in have]
        db.add(AppSetting(key="grants_v43_developer", value="done"))
    if not db.scalar(select(Process).limit(1)):
        for i, (n, mach, cons, cx, fin) in enumerate(DEFAULT_PROCESSES, start=1):
            db.add(Process(name=n, default_sequence=i * 10, requires_machine=mach, consumes_material=cons,
                           complexity=cx, is_final=fin, is_optional=n in OPTIONAL_PROCESSES, workspace=WORKSPACE_OF.get(n, ""),
                           is_default=n not in OPTIONAL_PROCESSES))
    have = {c.name for c in db.scalars(select(InventoryCategory))}
    for n, sheets in DEFAULT_CATEGORIES:
        if n not in have:
            db.add(InventoryCategory(name=n, tracks_sheets=sheets))
    have = {a.code for a in db.scalars(select(Achievement))}
    from app.services.performance import ACHIEVEMENTS as AWI_ACHIEVEMENTS
    for code, title, desc, xp in list(DEFAULT_ACHIEVEMENTS) + list(AWI_ACHIEVEMENTS):
        if code not in have:
            db.add(Achievement(code=code, title=title, description=desc, xp_reward=xp))
    db.flush()
    _seed_materials(db)
    _seed_templates(db)


def _norm(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


def _seed_materials(db: Session) -> None:
    """Idempotent: adds the predefined specs that are missing, never edits or removes what the owner configured.
    A spec is 'present' when an existing material has the same family+grade, or the same name ignoring spaces/case
    (so an old install's 'SS304' is recognised and not duplicated)."""
    existing = list(db.scalars(select(Material)))
    taken = {_norm(m.name) for m in existing} | {_norm(m.family) + _norm(m.grade) for m in existing if m.family}
    for family, grade, name, dens, lo, hi, thick in DEFAULT_MATERIALS:
        if _norm(name) in taken or _norm(family) + _norm(grade) in taken:
            continue
        m = Material(name=name, family=family, grade=grade, density_g_cm3=Decimal(dens),
                     min_thickness_mm=Decimal(lo), max_thickness_mm=Decimal(hi))
        db.add(m)
        db.flush()
        for t in thick:
            db.add(MaterialThickness(material_id=m.id, thickness_mm=Decimal(t)))
    have = {(s.length_mm, s.width_mm) for s in db.scalars(select(SheetSize))}
    names = {s.name for s in db.scalars(select(SheetSize))}
    for n, length, width in DEFAULT_SHEET_SIZES:
        if (Decimal(length), Decimal(width)) not in have and n not in names:
            db.add(SheetSize(name=n, length_mm=Decimal(length), width_mm=Decimal(width), is_standard=True))
    db.flush()


TEMPLATE_PROCESSES = [  # name, requires_machine, consumes_material, complexity, is_final
    ("Welding", False, False, 3, False), ("Grinding", False, False, 2, False), ("Painting", False, False, 2, False),
    ("Inspection", False, False, 1, True)]


def _seed_templates(db: Session) -> None:
    """Idempotent: adds the optional fabrication stages (never part of the default workflow) and the sample template
    'MS Fabricated Product' when they are missing. Existing processes and templates are never modified."""
    from app.models import ProcessTemplate, ProcessTemplateStep
    existing = {p.name: p for p in db.scalars(select(Process))}
    top = max([p.default_sequence for p in existing.values()] or [0])
    for i, (n, mach, cons, cx, fin) in enumerate(TEMPLATE_PROCESSES, start=1):
        if n not in existing:
            p = Process(name=n, default_sequence=top + i * 10, requires_machine=mach, consumes_material=cons, complexity=cx,
                        is_final=fin, is_optional=True, is_default=False)
            db.add(p)
            existing[n] = p
    db.flush()
    if not db.scalar(select(ProcessTemplate).where(ProcessTemplate.name == "MS Fabricated Product")):
        names = ["Laser Cutting", "Bending", "Welding", "Grinding", "Painting", "Inspection"]
        if all(n in existing and existing[n].is_enabled for n in names):
            t = ProcessTemplate(name="MS Fabricated Product", description="Laser cut, bend, weld, grind, paint, inspect")
            db.add(t)
            db.flush()
            for i, n in enumerate(names, start=1):
                db.add(ProcessTemplateStep(template_id=t.id, process_id=existing[n].id, sequence=i * 10))
    db.flush()
