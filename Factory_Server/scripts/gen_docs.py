"""Regenerates documentation artefacts FROM THE CODE so they cannot drift:
     python -m scripts.gen_docs [output_dir]
  -> er_diagram.(png|svg|dot), architecture.(png|svg), API_Reference.md, openapi.json, feature_map data
Requires graphviz `dot` on PATH for the diagrams (optional: .dot sources are always written)."""
import html
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from app.core.db import Base
import app.models  # noqa: F401
from app.main import app

ROUTERS = ["auth", "users", "catalog", "inventory", "sheets", "orders", "production", "employees", "excel", "templates",
           "insights", "notifications", "dashboard", "files", "imports", "reports", "jobtitles", "maintenance", "awi", "skills", "performance",
           "drawings", "workspaces", "storage", "owner"]


def _perms(route) -> list[str]:
    out = []
    for d in route.dependant.dependencies:
        c = d.call
        if getattr(c, "__name__", "") == "dep" and c.__closure__:
            for cell in c.__closure__:
                if isinstance(cell.cell_contents, tuple):
                    out += list(cell.cell_contents)
    return out


def _is_auth(route) -> bool:
    names = {getattr(d.call, "__name__", "") for d in route.dependant.dependencies}
    return bool(names & {"dep", "current_user"}) or any(
        getattr(sd.call, "__name__", "") in ("current_user",) for d in route.dependant.dependencies for sd in d.dependencies)


def er_dot() -> str:
    lines = ["digraph ER {", '  rankdir=LR; fontname="Helvetica"; node [shape=plain fontname="Helvetica" fontsize=10];',
             '  edge [fontsize=8 color="#607d8b"];']
    for t in sorted(Base.metadata.tables.values(), key=lambda t: t.name):
        rows = []
        for c in t.columns:
            tag = "PK" if c.primary_key else ("FK" if c.foreign_keys else "")
            tag_html = f"<B>{tag}</B>" if tag else " "
            rows.append(f'<TR><TD ALIGN="LEFT" PORT="{c.name}">{c.name}</TD>'
                        f'<TD ALIGN="LEFT"><FONT COLOR="#78909c">{html.escape(str(c.type))}</FONT></TD><TD>{tag_html}</TD></TR>')
        lines.append(f'  {t.name} [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3">'
                     f'<TR><TD COLSPAN="3" BGCOLOR="#263238"><FONT COLOR="white"><B>{t.name}</B></FONT></TD></TR>{"".join(rows)}</TABLE>>];')
    for t in Base.metadata.tables.values():
        for fk in t.foreign_keys:
            lines.append(f"  {t.name} -> {fk.column.table.name} [label=\"{fk.parent.name}\"];")
    lines.append("}")
    return "\n".join(lines)


ARCH_DOT = r'''digraph ARCH {
  rankdir=LR; fontname="Helvetica"; node [fontname="Helvetica" fontsize=11 shape=box style="rounded,filled" fillcolor="#eceff1"];
  subgraph cluster_phones { label="Mobile devices (Flutter / Android)"; style=dashed;
    owner [label="Owner dashboard"]; admin [label="Administrator app"]; employee [label="Employee app\n(offline queue + SQLite)"]; }
  vpn [label="Wi-Fi LAN  /  WireGuard VPN\n(no public PostgreSQL)" shape=ellipse fillcolor="#fff8e1"];
  subgraph cluster_pc { label="Factory computer (single source of truth)"; style=dashed;
    api [label="FastAPI\nREST + WebSocket" fillcolor="#e3f2fd"];
    rules [label="Business rules\nworkflow / inventory ledger / XP" fillcolor="#e8f5e9"];
    db [label="PostgreSQL\n(localhost only)" shape=cylinder fillcolor="#fce4ec"];
    files [label="File storage\ndrawings / attachments" shape=folder];
    bk [label="Backup\nnightly zip (db + files)" shape=note]; }
  owner -> vpn; admin -> vpn; employee -> vpn;
  vpn -> api [label="HTTPS / WSS"];
  api -> rules -> db; api -> files; api -> vault; guardian -> db [style=dashed]; guardian -> files [style=dashed]; db -> bk [style=dashed]; files -> bk [style=dashed];
  api -> employee [label="realtime events\n(after DB commit)" style=dashed constraint=false];
}'''


def render(dot_src: str, out: Path, name: str):
    (out / f"{name}.dot").write_text(dot_src)
    if shutil.which("dot"):
        for fmt in ("png", "svg"):
            subprocess.run(["dot", f"-T{fmt}", "-Gdpi=130", str(out / f"{name}.dot"), "-o", str(out / f"{name}.{fmt}")], check=True)


def _typ(v: dict) -> str:
    if v.get("type"):
        return "number" if v["type"] in ("number", "integer") else v["type"]
    for alt in v.get("anyOf", []):
        if alt.get("type") and alt["type"] != "null":
            return "number" if alt["type"] in ("number", "integer") else alt["type"]
        if alt.get("type") == "string" and alt.get("pattern"):
            return "number"
    return v.get("format") or "object"


def api_md() -> str:
    oas = app.openapi()
    comps = oas.get("components", {}).get("schemas", {})

    def schema_fields(ref_or_schema) -> str:
        s = ref_or_schema
        if "$ref" in s:
            s = comps.get(s["$ref"].split("/")[-1], {})
        props, req = s.get("properties", {}), set(s.get("required", []))
        if not props:
            return "(free-form JSON)"
        return ", ".join(f"`{k}`{'*' if k in req else ''}: {_typ(v)}" for k, v in props.items())

    md = ["# Factory Tantra API Reference", "",
          "Generated from the running code (`python -m scripts.gen_docs`). Interactive Swagger UI: `http://<server>:8000/docs`, "
          "OpenAPI JSON: `/openapi.json`.", "",
          "**Authentication:** `Authorization: Bearer <access_token>` from `POST /auth/login`. `*` marks required body fields. "
          "\"Needs\" lists the permission codes the caller must hold (all of them); roles are configurable, so check `GET /auth/me`.", "",
          "## Error format", "",
          "Errors are JSON `{\"detail\": ...}`. `detail` is a string, a list of validation problems (422), or an object "
          "`{\"message\", \"errors\": [...]}` for bulk operations.", "",
          "| Code | Meaning |", "|---|---|",
          "| 400 | Bad request (e.g. wrong old password) |", "| 401 | Missing/invalid/expired token or deactivated account |",
          "| 403 | Authenticated but missing permission / not assigned to the task |", "| 404 | Not found |",
          "| 409 | Conflict with current state (insufficient stock, dependency not met, overproduction, duplicate name) |",
          "| 413 / 415 | Upload too large / file type not allowed |", "| 422 | Validation failed (nothing saved) |",
          "| 423 | Account temporarily locked after repeated failed logins |", "| 429 | Rate limit exceeded (login) |", ""]
    route_info = {}
    for m in ROUTERS:
        mod = importlib.import_module(f"app.api.{m}")
        from fastapi import APIRouter
        for rt in [v for v in vars(mod).values() if isinstance(v, APIRouter)]:  # a module may hold several routers
            for r in rt.routes:
                for meth in getattr(r, "methods", []) or []:
                    route_info[(r.path, meth.lower())] = (m, _perms(r), _is_auth(r))
    groups: dict[str, list] = {}
    for path, ops in sorted(oas["paths"].items()):
        for meth, op in ops.items():
            mod, perms, auth = route_info.get((path, meth), ("system", [], False))
            groups.setdefault(mod, []).append((path, meth, op, perms, auth))
    for mod in ROUTERS + ["system"]:
        if mod not in groups:
            continue
        md += [f"## {mod}", ""]
        for path, meth, op, perms, auth in groups[mod]:
            md.append(f"### `{meth.upper()} {path}`")
            needs = ", ".join(f"`{p}`" for p in perms) if perms else ("any signed-in user" if auth else "public")
            md.append(f"Needs: {needs}")
            params = [p for p in op.get("parameters", [])]
            if params:
                md.append("")
                md.append("Parameters: " + ", ".join(f"`{p['name']}` ({p['in']}{', required' if p.get('required') else ''})" for p in params))
            body = op.get("requestBody", {}).get("content", {})
            if "application/json" in body:
                md.append("")
                md.append("Body (JSON): " + schema_fields(body["application/json"]["schema"]))
            elif "multipart/form-data" in body:
                md.append("")
                md.append("Body (multipart/form-data): " + schema_fields(body["multipart/form-data"]["schema"]))
            md.append("")
    md += ["## WebSocket", "",
           "`GET /ws?token=<access_token>` (upgrade to WebSocket). Server pushes JSON `{\"event\": name, \"payload\": {...}}`. "
           "Send the text `ping` to receive `pong` (keep-alive). Invalid/deactivated tokens are closed with code 4401.", "",
           "| Event | Sent to | Payload |", "|---|---|---|",
           "| `production.updated` | `orders.read` | step_id, component_id, completed, pending, status |",
           "| `task.changed` | `orders.read` | step_id, status |", "| `order.created` / `order.updated` | `orders.read` | order_id |",
           "| `order.status` | `orders.read` | order_id, status |", "| `workflow.changed` | `orders.read` | component_id |",
           "| `inventory.changed` | `inventory.read` | item_id, quantity, reserved, kind |",
           "| `machine.changed` | `machines.read` | machine_id, status |",
           "| `notification` | target users | kind, title, body (+ ids) |", "| `session.revoked` | that user | user_id |", "",
           "Events are queued during a request and sent only **after the database commit succeeds**, so a rolled-back "
           "change is never broadcast. After any reconnect call `GET /sync/notifications?since_id=<last id>` to fetch what was missed.", "",
           "## Example requests", "", "```bash",
           "# login",
           "curl -X POST http://SERVER:8000/auth/login -H 'Content-Type: application/json' \\",
           "     -d '{\"username\":\"owner\",\"password\":\"...\",\"device_name\":\"curl\"}'", "",
           "# record 5 finished pieces on task 12 (idempotent with client_op_id)",
           "curl -X POST http://SERVER:8000/tasks/12/progress -H \"Authorization: Bearer $TOKEN\" \\",
           "     -H 'Content-Type: application/json' -d '{\"completed\":5,\"client_op_id\":\"phone1-0001\"}'", "",
           "# remove 2 sheets from stock",
           "curl -X POST http://SERVER:8000/inventory/3/transactions -H \"Authorization: Bearer $TOKEN\" \\",
           "     -H 'Content-Type: application/json' -d '{\"kind\":\"remove\",\"quantity\":2,\"note\":\"scrap rack\"}'", "```"]
    return "\n".join(md)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/generated")
    out.mkdir(parents=True, exist_ok=True)
    render(er_dot(), out, "er_diagram")
    render(ARCH_DOT, out, "architecture")
    (out / "API_Reference.md").write_text(api_md())
    (out / "openapi.json").write_text(json.dumps(app.openapi(), indent=2))
    print(f"Generated into {out}: {sorted(p.name for p in out.iterdir())}")
