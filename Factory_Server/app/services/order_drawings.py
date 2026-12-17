"""V4.2 order drawing manifest.

The Excel sheet is the list of drawings an order needs (column "pdf name" / "pdf"). The order is given the folder(s) that hold its
PDFs (<root>/<company>/<variant>). Matching looks ONLY inside those folders and answers, per part:

  linked     already linked to a drawing (never touched here)
  exact      one file whose name equals the Excel name (case, spaces, dashes, ".pdf" ignored)  -> linked automatically
  probable   one file that is the same drawing but spelt/revisioned differently             -> one click by an administrator
  choose     several different candidates, or only similar names                              -> an administrator picks
  not_found  nothing in the folder(s)
  no_folder  the order has no drawing folder yet
  no_name    the part has no pdf name / drawing number / part number to look for

Nothing is ever replaced or deleted. Extra PDFs in the folder (not in Excel) are listed as "unlisted", never linked."""
import difflib
import logging
import os
import re
import unicodedata
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import (Component, DrawingFile, DrawingFolder, Order, OrderDrawingFolder, Suborder, User)
from app.services import drawings as svc
from app.services.audit import audit

log = logging.getLogger("tantra.order_drawings")
CLOSED_ORDERS = ("completed", "cancelled", "removed")
_CONFUSABLE = str.maketrans({"o": "0", "l": "1", "i": "1"})


# ------------------------------------------------------------------------------------------------ names
def clean_pdf_name(v) -> str:
    """An Excel cell -> a plain file name. Tolerates spaces, quotes, a pasted path, '.pdf' (even twice), numbers stored as 105.0."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = unicodedata.normalize("NFKC", str(v)).replace("\u200b", "").strip().strip("\"'").strip()
    s = re.split(r"[\\/]", s)[-1]
    s = re.sub(r"\s+", " ", s).strip()
    if re.fullmatch(r"\d+\.0", s):
        s = s[:-2]
    return s[:300]


def stem(s: str) -> str:
    s = (s or "").strip()
    while s.lower().endswith(".pdf"):
        s = s[:-4].rstrip()
    return s


def name_key(s: str) -> str:
    """Exact-name key: letters and digits only, lower case, extension dropped."""
    return svc.norm(stem(unicodedata.normalize("NFKC", s or "")))


def base_key(s: str) -> str:
    """Name key without a trailing revision tag (BR-105 R2 -> br105)."""
    st = stem(unicodedata.normalize("NFKC", s or ""))
    m = svc._REV_NAME.search(st)
    if m and svc.norm(st[:m.start()]):
        st = st[:m.start()]
    return svc.norm(st)


def loose_key(s: str) -> str:
    return base_key(s).translate(_CONFUSABLE)


def _similar(a: str, b: str) -> bool:
    if len(a) < 4 or len(b) < 4:
        return False
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    if len(short) >= 5 and short in long_ and len(short) / len(long_) >= 0.6:
        return True
    return len(a) >= 5 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.88


# ------------------------------------------------------------------------------------------------ folders of an order
def order_files(db: Session, order_id: int) -> tuple[list[tuple[int, str]], list[DrawingFile]]:
    scopes = svc.order_scopes(db, order_id)
    if not scopes:
        return scopes, []
    fids = {fid for fid, _ in scopes}
    rows = db.scalars(select(DrawingFile).where(DrawingFile.status == "active", DrawingFile.folder_id.in_(fids))
                      .order_by(DrawingFile.id)).all()
    return scopes, [f for f in rows if svc.in_scopes(f, scopes)]


def _relative_parts(path: str) -> list[str] | None:
    """Folder names below the approved root (company, variant ...), or None when no root is configured / path is outside."""
    for r in svc.allowed_roots():
        if svc._inside(path, r):
            rel = os.path.relpath(os.path.realpath(path), os.path.realpath(r))
            return [] if rel == "." else [p for p in re.split(r"[\\/]+", rel) if p]
    return None


def folder_warnings(db: Session, order: Order, path: str) -> list[str]:
    """Advice only - an administrator may still choose any folder inside the approved root."""
    out = []
    parts = _relative_parts(path)
    if parts is not None:
        if len(parts) == 0:
            out.append("This is the whole drawing library, not one company's folder. Choose the variant folder inside the company folder.")
        elif len(parts) == 1:
            out.append("This is a company folder. If the company has variant folders, choose the variant inside it.")
        if parts:
            from app.services import drawing_library as lib
            amap = lib.alias_map(db)
            ck = lib.resolve(amap, "company", parts[0])
            ok = lib.resolve(amap, "company", order.company.name if order.company else "")
            if ck and ok and ck != ok:
                out.append(f"The folder belongs to '{parts[0]}' but this order is for '{order.company.name}'. Check that it is the right folder.")
    return out


def attach_folder(db: Session, user: User, order: Order, path: str, label: str = "") -> dict:
    """Give an order its drawing folder. The folder is registered (and scanned) if the library does not know it yet; a folder inside
    an already registered library folder is attached as a sub-folder of it, so nothing is indexed twice. Raises ValueError with a
    message the administrator can act on. Idempotent."""
    resolved = svc.validate_folder_path(path)
    acc = svc.accessibility(resolved)
    if acc["state"] not in ("ok", "empty"):
        raise ValueError(acc["message"])
    key = svc.path_key(resolved)
    folders = list(db.scalars(select(DrawingFolder)))
    sub = ""
    target = next((f for f in folders if (f.path_key or svc.path_key(f.path)) == key), None)
    if target is None:       # inside an active registered folder -> use that folder with a sub-path
        for f in sorted(folders, key=lambda x: -len(x.path_key or svc.path_key(x.path))):
            fk = f.path_key or svc.path_key(f.path)
            if f.is_active and key.startswith(fk + "/"):
                target, sub = f, resolved.replace("\\", "/")[len(fk):].strip("/")
                break
    if target is None:
        dup = svc.find_duplicate_folder(db, resolved)
        if dup:
            raise ValueError(dup)
        parts = _relative_parts(resolved) or []
        target = DrawingFolder(path=resolved, path_key=key, label=(label.strip() or " / ".join(parts[-2:]) or Path(resolved).name),
                               created_by=user.id, verify_state=acc["state"], last_verified_at=svc._now())
        db.add(target)
        db.flush()
        audit(db, user, "drawings.folder_add", "drawing_folder", target.id, {"path": resolved, "order_id": order.id})
    elif not target.is_active:
        target.is_active, target.verify_state, target.last_verified_at = True, acc["state"], svc._now()
    link = db.scalar(select(OrderDrawingFolder).where(OrderDrawingFolder.order_id == order.id, OrderDrawingFolder.folder_id == target.id,
                                                      OrderDrawingFolder.subpath == sub))
    created = link is None
    if created:
        db.add(OrderDrawingFolder(order_id=order.id, folder_id=target.id, subpath=sub, linked_by=user.id))
        db.flush()
        audit(db, user, "orders.drawing_folder_attach", "order", order.id, {"folder_id": target.id, "path": resolved, "subpath": sub})
    scan = svc.scan_folder(db, target, user)          # also auto-links exact matches for every order that uses the folder
    auto_link_order(db, user, order)                  # ... and always for THIS order, even when the folder was already indexed
    return {"folder_id": target.id, "subpath": sub, "created": created, "scan": scan, "warnings": folder_warnings(db, order, resolved)}


def detach_folder(db: Session, user: User, order: Order, folder_id: int, subpath: str = "") -> bool:
    """Remove the order's link to a folder. Drawings already linked to parts stay linked."""
    row = db.scalar(select(OrderDrawingFolder).where(OrderDrawingFolder.order_id == order.id, OrderDrawingFolder.folder_id == folder_id,
                                                     OrderDrawingFolder.subpath == (subpath or "").strip("/")))
    legacy = db.scalar(select(DrawingFolder).where(DrawingFolder.id == folder_id, DrawingFolder.order_id == order.id))
    if not row and not legacy:
        return False
    if row:
        db.delete(row)
    if legacy and not (subpath or "").strip("/"):
        legacy.order_id = None
    db.flush()
    audit(db, user, "orders.drawing_folder_detach", "order", order.id, {"folder_id": folder_id, "subpath": subpath})
    return True


# ------------------------------------------------------------------------------------------------ matching
def _wanted(c: Component) -> tuple[str, str]:
    """(name to look for, where it came from)."""
    n = clean_pdf_name(getattr(c, "pdf_name", ""))
    if n:
        return n, "pdf name"
    for src, v in (("drawing number", c.drawing_number), ("part number", c.part_number)):
        n = clean_pdf_name(v)
        if n:
            return n, src
    return "", ""


def _cand(f: DrawingFile, reason: str, rank: int) -> dict:
    return {"drawing_file_id": f.id, "filename": f.filename, "rel_path": f.rel_path.split("#replaced-")[0], "folder_id": f.folder_id,
            "revision": f.revision, "reason": reason, "rank": rank, "sha256": f.sha256,
            "unreadable": bool((f.meta or {}).get("read_error")), "duplicate_of_id": f.duplicate_of_id}


def classify(name: str, files: list[DrawingFile]) -> tuple[str, list[dict]]:
    """-> (state, candidates) for one wanted name against the files of the order's folders. Pure: writes nothing."""
    if not name:
        return "no_name", []
    ek, bk, lk = name_key(name), base_key(name), loose_key(name)
    exact, base, similar = [], [], []
    for f in files:
        fstem = stem(f.filename)
        fe, fb, fl = name_key(fstem), base_key(fstem), loose_key(fstem)
        if ek and fe == ek:
            exact.append(_cand(f, "same file name", 1))
        elif bk and fb == bk:
            base.append(_cand(f, "same drawing, different revision or suffix", 2))
        elif lk and fl == lk:
            base.append(_cand(f, "same name apart from look-alike characters (O/0, I/l/1)", 3))
        elif _similar(bk, fb):
            similar.append(_cand(f, "similar file name", 4))
    for group, state_if_one in ((exact, "exact"), (base, "probable")):
        if group:
            distinct = {c["sha256"] for c in group}
            if len(distinct) == 1:
                best = sorted(group, key=lambda c: (c["unreadable"], c["duplicate_of_id"] is not None, c["drawing_file_id"]))
                st = state_if_one if not best[0]["unreadable"] else "probable"
                if best[0]["unreadable"]:
                    best[0]["reason"] += " (the PDF could not be read - check the file)"
                return st, best
            return "choose", sorted(group, key=lambda c: (c["rank"], c["filename"]))[:8]
    if similar:
        return "choose", sorted(similar, key=lambda c: c["filename"])[:8]
    return "not_found", []


def manifest(db: Session, order: Order) -> dict:
    """Everything an administrator needs to see for the order's drawings. Read-only."""
    scopes, files = order_files(db, order.id)
    folders = {f.id: f for f in db.scalars(select(DrawingFolder).where(DrawingFolder.id.in_([fid for fid, _ in scopes] or [0])))}
    comps = db.scalars(select(Component).join(Suborder).where(Suborder.order_id == order.id, Component.lifecycle != "cancelled")
                       .order_by(Suborder.suborder_number, Component.id)).unique().all()
    rows, used = [], set()
    warnings = []
    for fid, sub in scopes:
        f = folders.get(fid)
        if f and f.verify_state not in ("ok", "empty"):
            warnings.append(f"Folder '{f.label or f.path}' was not reachable at the last check ({f.verify_state}).")
        elif f and not any(x.folder_id == fid for x in files):
            warnings.append(f"Folder '{f.label or f.path}'{(' / ' + sub) if sub else ''} has no PDFs indexed yet - scan it or check the path.")
    for c in comps:
        want, src = _wanted(c)
        cur = svc.active_link(db, c.id)
        row = {"component_id": c.id, "suborder": c.suborder.suborder_number, "part": c.name, "part_number": c.part_number,
               "drawing_number": c.drawing_number, "pdf_name": clean_pdf_name(c.pdf_name), "looked_for": want, "looked_for_source": src,
               "candidates": [], "linked": None}
        if cur:
            lf = db.get(DrawingFile, cur.drawing_file_id)
            ds = svc.drawing_state(db, c)
            row["linked"] = {"drawing_file_id": lf.id, "filename": lf.filename, "status": lf.status, "state": ds.get("state")}
            row["state"] = "linked" if ds.get("state") == "ok" else "link_problem"
            row["message"] = "" if row["state"] == "linked" else ds.get("message", "The linked drawing needs attention")
            if want and name_key(want) != name_key(stem(lf.filename)) and base_key(want) != base_key(stem(lf.filename)):
                row["differs_from_excel"] = True
            used.add(lf.id)
        elif not scopes:
            row["state"], row["message"] = "no_folder", "This order has no drawing folder yet."
        else:
            state, cands = classify(want, files)
            row["state"], row["candidates"] = state, cands
            row["message"] = {"no_name": "No pdf name, drawing number or part number to look for.",
                              "not_found": "No matching PDF in the order's drawing folder.",
                              "choose": "Several possible PDFs - an administrator must choose.",
                              "probable": "One likely PDF - check and confirm.", "exact": "Exact match."}.get(state, "")
            used.update(x["drawing_file_id"] for x in cands)
        rows.append(row)
    counts = {k: sum(1 for r in rows if r["state"] == k) for k in
              ("linked", "exact", "probable", "choose", "not_found", "no_folder", "no_name", "link_problem")}
    unlisted = [{"drawing_file_id": f.id, "filename": f.filename, "rel_path": f.rel_path.split("#replaced-")[0]}
                for f in files if f.id not in used]
    return {"order_id": order.id, "order_number": order.order_number, "has_folder": bool(scopes),
            "folders": [{"folder_id": fid, "subpath": sub, "label": folders[fid].label if fid in folders else "",
                         "path": (folders[fid].path + (os.sep + sub if sub else "")) if fid in folders else ""} for fid, sub in scopes],
            "summary": {"parts": len(rows), **counts, "pdfs_in_folder": len(files), "unlisted_pdfs": len(unlisted)},
            "warnings": warnings, "rows": rows, "unlisted_files": unlisted}


# ------------------------------------------------------------------------------------------------ linking
def auto_link_order(db: Session, user: User, order: Order, include_probable: bool = False) -> list[int]:
    """Link every part whose state is 'exact' (and, only when asked, 'probable'). Never replaces an existing link."""
    m = manifest(db, order)
    wanted = {"exact"} | ({"probable"} if include_probable else set())
    done = []
    for r in m["rows"]:
        if r["state"] not in wanted or not r["candidates"]:
            continue
        f = db.get(DrawingFile, r["candidates"][0]["drawing_file_id"])
        c = db.get(Component, r["component_id"])
        if not f or f.status != "active" or svc.active_link(db, c.id):
            continue
        try:
            svc.link_drawing(db, user, c, f,
                             reason="auto: exact name match in the order's drawing folder" if r["state"] == "exact"
                             else "confirmed: probable match in the order's drawing folder")
            done.append(c.id)
        except (ValueError, PermissionError):
            continue
    if done:
        audit(db, user, "drawings.auto_link", "order", order.id, {"components": done, "probable_included": include_probable})
    return done


def order_creator_id(db: Session) -> int | None:
    """Scheduled scans have no user; links need one for the audit trail -> the first active administrator."""
    from app.models import Role
    return db.scalar(select(User.id).join(Role, Role.id == User.role_id).where(Role.name == "admin", User.is_active.is_(True)).order_by(User.id).limit(1))


def orders_of_folder(db: Session, folder_id: int) -> list[Order]:
    ids = set(db.scalars(select(OrderDrawingFolder.order_id).where(OrderDrawingFolder.folder_id == folder_id)))
    ids |= set(db.scalars(select(DrawingFolder.order_id).where(DrawingFolder.id == folder_id, DrawingFolder.order_id.is_not(None))))
    if not ids:
        return []
    return list(db.scalars(select(Order).where(Order.id.in_(ids), Order.status.notin_(CLOSED_ORDERS))))


def auto_link_after_scan(db: Session, folder: DrawingFolder, user: User | None) -> int:
    """Called after a folder was scanned: new PDFs may complete an order's manifest. A failure here must never break the scan."""
    n = 0
    try:
        with db.begin_nested():
            actor = user
            if actor is None:
                uid = order_creator_id(db)
                actor = db.get(User, uid) if uid else None
            if actor is None:
                return 0
            for o in orders_of_folder(db, folder.id):
                n += len(auto_link_order(db, actor, o))
    except Exception:      # noqa: BLE001
        log.exception("auto-link after scan failed for folder %s", folder.id)
    return n
