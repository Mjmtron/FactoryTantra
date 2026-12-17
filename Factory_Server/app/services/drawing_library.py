"""V4.0 Drawing Vault library layer: server-side folder browser, administrator-managed aliases, folder-hierarchy
(company / product / variant) interpretation and the matching signals built on them.

Safety rules: the browser can only look inside DRAWING_ALLOWED_ROOTS (symlinks are resolved first, so a link that leaves a root is
refused); nothing here ever links a drawing - it only reports evidence, and uncertain results stay for an administrator to decide."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path, PurePosixPath

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AppSetting, Company, ComponentDrawing, DrawingAlias, DrawingFile, DrawingFolder
from app.services.drawings import _inside, allowed_roots, norm, path_key, validate_folder_path

KINDS = ("company", "product", "variant")
MAX_ENTRIES = 500


# ---- aliases -------------------------------------------------------------------------------------------------
def alias_map(db: Session) -> dict[tuple[str, str], str]:
    """(kind, normalised alias) -> normalised canonical key."""
    return {(a.kind, a.alias_key): a.canonical_key for a in db.scalars(select(DrawingAlias))}


def resolve(amap: dict, kind: str, name: str | None) -> str:
    k = norm(name)
    return amap.get((kind, k), k)


def spellings(amap: dict, kind: str, canonical_key: str) -> set[str]:
    """Every normalised spelling that means the same thing as canonical_key (itself + its aliases)."""
    return {canonical_key} | {ak for (kd, ak), ck in amap.items() if kd == kind and ck == canonical_key}


def known_company_keys(db: Session, amap: dict) -> set[str]:
    keys = {norm(n) for n in db.scalars(select(Company.name))}
    keys |= {ck for (kd, _ak), ck in amap.items() if kd == "company"}
    keys |= {ak for (kd, ak) in amap if kd == "company"}
    return {k for k in keys if k}


def validate_alias(db: Session, kind: str, alias: str, canonical: str, exclude_id: int | None = None) -> tuple[str, str]:
    """Returns (alias_key, canonical_key) or raises ValueError with an actionable message."""
    if kind not in KINDS:
        raise ValueError("kind must be company, product or variant")
    ak, ck = norm(alias), norm(canonical)
    if not ak or not ck:
        raise ValueError("Alias and canonical name must contain letters or digits")
    if ak == ck:
        raise ValueError("The alias is the same as the canonical name once spaces and punctuation are ignored; no alias is needed")
    rows = db.scalars(select(DrawingAlias).where(DrawingAlias.kind == kind)).all()
    for r in rows:
        if exclude_id and r.id == exclude_id:
            continue
        if r.alias_key == ak:
            raise ValueError(f"'{r.alias}' is already an alias of '{r.canonical}'")
        if r.alias_key == ck:
            raise ValueError(f"'{canonical}' is itself an alias of '{r.canonical}'. Use that name as the canonical name")
        if r.canonical_key == ak:
            raise ValueError(f"'{alias}' is already used as a canonical name (other aliases point to it)")
    return ak, ck


# ---- hierarchy -----------------------------------------------------------------------------------------------
def hierarchy(rel_path: str) -> dict:
    """Interpret <company>/<product>/<variant>/file.pdf (depth varies; missing levels are empty). Only the first three folder
    levels carry meaning; deeper levels are just part of the shown location."""
    parts = [p for p in PurePosixPath((rel_path or "").split("#replaced-")[0]).parts]
    dirs = parts[:-1]
    return {"company": dirs[0] if len(dirs) >= 1 else "", "product": dirs[1] if len(dirs) >= 2 else "",
            "variant": dirs[2] if len(dirs) >= 3 else "", "folder": "/".join(dirs)}


def file_context(f: DrawingFile, folder: DrawingFolder | None, amap: dict) -> dict:
    h = hierarchy(f.rel_path) if (folder is None or folder.order_id is None) else {"company": "", "product": "", "variant": "", "folder": hierarchy(f.rel_path)["folder"]}
    return {**h, "company_key": resolve(amap, "company", h["company"]), "product_key": resolve(amap, "product", h["product"]),
            "variant_key": resolve(amap, "variant", h["variant"])}


def component_context(comp, amap: dict) -> dict:
    order = comp.suborder.order
    pool = norm(" ".join([comp.suborder.description or "", order.description or "", order.category or "", comp.name or "", comp.description or "", comp.part_number or "",
                          comp.drawing_number or ""]))
    return {"company": order.company.name if order.company else "", "company_key": resolve(amap, "company", order.company.name if order.company else ""),
            "pool": pool}


def _in_pool(amap: dict, kind: str, key: str, pool: str) -> bool:
    return bool(key) and any(len(s) >= 3 and s in pool for s in spellings(amap, kind, key))


def signals_for(fctx: dict, cctx: dict, amap: dict, known_companies: set[str]) -> dict:
    cm = bool(fctx["company_key"]) and fctx["company_key"] == cctx["company_key"]
    mismatch = (bool(fctx["company_key"]) and bool(cctx["company_key"]) and fctx["company_key"] in known_companies
                and fctx["company_key"] != cctx["company_key"])
    pm = _in_pool(amap, "product", fctx["product_key"], cctx["pool"])
    vm = _in_pool(amap, "variant", fctx["variant_key"], cctx["pool"])
    notes = []
    if cm:
        notes.append(f"company folder matches ({fctx['company']})")
    if mismatch:
        notes.append(f"sits in another company's folder ({fctx['company']})")
    if pm:
        notes.append(f"product folder matches ({fctx['product']})")
    if vm:
        notes.append(f"variant folder matches ({fctx['variant']})")
    return {"company_match": cm, "company_mismatch": mismatch, "product_match": pm, "variant_match": vm, "notes": notes}


def active_link_counts(db: Session) -> dict[int, int]:
    return dict(db.execute(select(ComponentDrawing.drawing_file_id, func.count()).where(ComponentDrawing.is_active)
                           .group_by(ComponentDrawing.drawing_file_id)).all())


# ---- folder browser ------------------------------------------------------------------------------------------
class BrowseError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def browse(db: Session, raw_path: str = "") -> dict:
    """List sub-folders of an approved directory. Never lists files, never leaves DRAWING_ALLOWED_ROOTS."""
    roots = allowed_roots()
    if not roots:
        raise BrowseError(409, "Folder browsing is disabled until the owner sets DRAWING_ALLOWED_ROOTS in .env "
                               "(for example D:\\Factory Tantra). Without approved roots the browser would expose the whole server.")
    registered = {f.path_key for f in db.scalars(select(DrawingFolder).where(DrawingFolder.is_active))}   # a REMOVED folder can be registered again
    if not (raw_path or "").strip():
        return {"path": "", "parent": None, "is_root_list": True, "entries": [
            {"name": Path(r).name or r, "path": r, "exists": os.path.isdir(r), "registered": path_key(os.path.realpath(r)) in registered,
             "has_subfolders": None, "pdf_count": None} for r in roots]}
    try:
        path = validate_folder_path(raw_path)
    except ValueError as e:
        raise BrowseError(403 if "outside" in str(e) else 422, str(e))
    if not os.path.isdir(path):
        raise BrowseError(404, "That folder does not exist on the server")
    if not os.access(path, os.R_OK | os.X_OK):
        raise BrowseError(403, "The server account has no permission to read this folder")
    entries, truncated = [], False
    try:
        with os.scandir(path) as it:
            for e in sorted(it, key=lambda x: x.name.lower()):
                if e.name.startswith("."):
                    continue
                try:
                    if not e.is_dir(follow_symlinks=True):
                        continue
                    real = os.path.realpath(e.path)
                    if not any(_inside(real, r) for r in roots):      # a link pointing out of the approved area is invisible
                        continue
                    with os.scandir(real) as sub:
                        names = list(sub)
                    entries.append({"name": e.name, "path": real, "exists": True, "registered": path_key(real) in registered,
                                    "has_subfolders": any(x.is_dir() and not x.name.startswith(".") for x in names),
                                    "pdf_count": sum(1 for x in names if x.name.lower().endswith(".pdf") and x.is_file())})
                except OSError:
                    continue
                if len(entries) >= MAX_ENTRIES:
                    truncated = True
                    break
    except OSError as ex:
        raise BrowseError(403, f"The folder cannot be read: {ex.strerror or ex}")
    parent = os.path.dirname(path.rstrip("\\/"))
    at_root = any(path_key(path) == path_key(os.path.realpath(r)) for r in roots)
    return {"path": path, "parent": None if at_root or not any(_inside(parent, r) for r in roots) else parent, "is_root_list": False,
            "at_root": at_root, "entries": entries, "truncated": truncated, "registered": path_key(path) in registered}


# ---- scan summary --------------------------------------------------------------------------------------------
SCAN_KEY = "drawings.last_scan"


def record_scan(db: Session, reports: list[dict], trigger: str) -> dict:
    from app.services.drawings import _now
    agg = {k: sum(int(r.get(k) or 0) for r in reports) for k in ("new", "modified", "moved", "missing", "reappeared", "duplicates", "unchanged", "unreadable")}
    summary = {"at": _now().isoformat(), "trigger": trigger, "folders_scanned": len(reports), **agg,
               "errors": [{"folder_id": r.get("folder_id"), "message": r["error"]} for r in reports if r.get("error")]}
    row = db.get(AppSetting, SCAN_KEY)
    if row:
        row.value = json.dumps(summary)
    else:
        db.add(AppSetting(key=SCAN_KEY, value=json.dumps(summary)))
    db.flush()
    return summary


def library_status(db: Session) -> dict:
    row = db.get(AppSetting, SCAN_KEY)
    last = json.loads(row.value) if row and row.value else None
    by_status = dict(db.execute(select(DrawingFile.status, func.count()).group_by(DrawingFile.status)).all())
    linked_ids = select(ComponentDrawing.drawing_file_id).where(ComponentDrawing.is_active)
    unmatched = db.scalar(select(func.count()).select_from(DrawingFile).where(
        DrawingFile.status == "active", DrawingFile.duplicate_of_id.is_(None), DrawingFile.id.not_in(linked_ids))) or 0
    folders = db.scalars(select(DrawingFolder).where(DrawingFolder.is_active)).all()
    last_scan = max((f.last_scan_at for f in folders if f.last_scan_at), default=None)
    return {"last_scan_at": last_scan, "last_scan": last, "total_indexed": by_status.get("active", 0), "missing_files": by_status.get("missing", 0),
            "replaced_versions": by_status.get("replaced", 0),
            "duplicate_files": db.scalar(select(func.count()).select_from(DrawingFile).where(DrawingFile.status == "active", DrawingFile.duplicate_of_id.is_not(None))) or 0,
            "unmatched_drawings": unmatched, "folder_errors": [{"folder_id": f.id, "message": f.last_scan_error} for f in folders if f.last_scan_error],
            "approved_roots_configured": bool(allowed_roots()), "folders": len(folders), "config": config_report()}


def config_report() -> dict:
    """What THIS running server actually loaded - so 'I set it in .env but nothing changed' can be answered in one look."""
    import concurrent.futures
    from app.core.config import ENV_FILE, get_settings
    s = get_settings()
    roots = allowed_roots()

    def isdir(p):
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        try:
            return ex.submit(os.path.isdir, p).result(timeout=max(s.drawing_check_timeout_s, 1))
        except Exception:
            return None            # did not answer in time (offline share)
        finally:
            ex.shutdown(wait=False)
    return {"env_file": str(ENV_FILE), "env_file_found": ENV_FILE.is_file(), "raw_value": s.drawing_allowed_roots,
            "roots": [{"path": r, "exists": isdir(r)} for r in roots], "os": "windows" if os.name == "nt" else "other"}
