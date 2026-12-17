"""Generates the machine-derivable reference documents from the REAL code, so they cannot drift:
API_Reference.md (OpenAPI), Database_Reference.md (SQLAlchemy metadata), Permissions_Matrix.md (core/permissions.py),
Environment_Variables.md (core/config.py).  Run from Factory_Server:  python tools/gen_reference.py <output-dir>"""
import re, sys, pathlib, inspect
sys.path.insert(0, ".")
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
from app.main import app as fastapi_app
from app.core import permissions as P, config
from app.core.db import Base
from app.core.version import APP_VERSION
import app.models as _models  # noqa
HDR = f"> Generated from the V{APP_VERSION} source code by `tools/gen_reference.py`. Do not edit by hand: change the code and regenerate.\n\n"

# ---- API -----------------------------------------------------------------------------------------------------------
sch = fastapi_app.openapi(); by_tag = {}
for path, ops in sch["paths"].items():
    for m, op in ops.items():
        if m not in ("get", "post", "put", "patch", "delete"): continue
        by_tag.setdefault((op.get("tags") or ["other"])[0], []).append((path, m.upper(), (op.get("summary") or "").replace("|", "/"), (op.get("description") or "").strip().split("\n")[0][:170].replace("|", "/")))
n = sum(len(v) for v in by_tag.values())
t = f"# API Reference\n\n{HDR}{n} operations in {len(by_tag)} groups. Interactive documentation is served by the running server at `/docs` (OpenAPI at `/openapi.json`). " \
    "Every endpoint except `/status`, `/health`, `/auth/login`, `/auth/refresh`, `/auth/web/*` needs `Authorization: Bearer <token>`; the permission each one needs is enforced on the server (see Permissions_Matrix).\n\n"
for tag in sorted(by_tag):
    t += f"## {tag}\n\n| Method | Path | Summary |\n|---|---|---|\n"
    for path, m, s, d in sorted(by_tag[tag]): t += f"| {m} | `{path}` | {d or s} |\n"
    t += "\n"
(out / "API_Reference.md").write_text(t, encoding="utf-8")

# ---- Database ------------------------------------------------------------------------------------------------------
tabs = Base.metadata.sorted_tables
t = f"# Database Reference\n\n{HDR}{len(tabs)} tables (PostgreSQL). Schema is managed only by Alembic migrations (`migrations/versions`). History tables (inventory, production, workflow, XP, inspections) are append-only: database triggers reject UPDATE/DELETE.\n\n"
for tb in tabs:
    t += f"## {tb.name}\n\n| Column | Type | Null | Notes |\n|---|---|---|---|\n"
    for c in tb.columns:
        notes = []
        if c.primary_key: notes.append("PK")
        for fk in c.foreign_keys: notes.append(f"FK -> {fk.column.table.name}.{fk.column.name}")
        if c.unique: notes.append("unique")
        t += f"| {c.name} | {str(c.type).split('(')[0] if 'JSONB' not in str(c.type) else 'JSONB'} | {'yes' if c.nullable else 'no'} | {'; '.join(notes)} |\n"
    t += "\n"
(out / "Database_Reference.md").write_text(t, encoding="utf-8")

# ---- Permissions ---------------------------------------------------------------------------------------------------
roles = P.DEFAULT_ROLES
from app.core.permissions import _ALL
def has(role, code):
    return "x" if code in roles[role][1] else ""
names = list(roles)
t = f"# Permissions Matrix\n\n{HDR}Default roles at installation. Roles are data: the owner can create custom roles and change grants (except the owner role, which always holds every **business** permission). " \
    "**Developer permissions (`dev.*`) are technical and separate**: the owner and admin roles do not receive them automatically, and the developer role holds no business permission.\n\n" \
    "| Role | Rank |\n|---|---|\n" + "".join(f"| {r} | {roles[r][0]} |\n" for r in names) + "\n"
t += "| Permission | Meaning | " + " | ".join(names) + " |\n|---|---|" + "---|" * len(names) + "\n"
for code, desc in sorted(P.ALL_PERMISSIONS.items()):
    cells = []
    for r in names:
        cells.append("x" if (r == "owner" and code in _ALL) or code in roles[r][1] else "")
    t += f"| `{code}` | {desc} | " + " | ".join(cells) + " |\n"
(out / "Permissions_Matrix.md").write_text(t, encoding="utf-8")

# ---- Environment variables -----------------------------------------------------------------------------------------
src = pathlib.Path("app/core/config.py").read_text().splitlines()
com = {}
for line in src:
    m = re.match(r"\s+(\w+): [\w\[\] |]+ = (.+?)(?:\s+#\s*(.*))?$", line)
    if m: com[m.group(1)] = m.group(3) or ""
S = config.Settings
t = f"# Environment Variables\n\n{HDR}Set in the `.env` file next to `run_server.py` (or as real environment variables). Names are the setting names in upper case. Changes need a server restart.\n\n| Variable | Default | Meaning |\n|---|---|---|\n"
secret = {"secret_key", "database_url"}
for name, f in S.model_fields.items():
    d = "(generated at install; secret)" if name in secret else (repr(f.default) if f.default != "" else "(empty)")
    t += f"| `{name.upper()}` | {d} | {com.get(name, '')} |\n"
(out / "Environment_Variables.md").write_text(t, encoding="utf-8")
print("reference docs written:", n, "operations,", len(tabs), "tables,", len(P.ALL_PERMISSIONS), "permissions,", len(S.model_fields), "settings")
