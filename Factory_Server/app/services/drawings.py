"""Drawing Vault service: index PDFs from administrator-selected folders (read-only), detect new / modified /
moved / missing files, guess metadata with a confidence value, suggest component matches, and decide who may
view a component's drawing. Original files are never written, renamed or deleted.

Not implemented (documented limitation): OCR of scanned PDFs and OS-level file watching; scans are stat-based
and cheap (unchanged size + mtime => file is not re-read), run on demand and on a timer."""
import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app.models import (Component, ComponentDrawing, ComponentProcess, DrawingFile, DrawingFolder, OrderDrawingFolder, ProductionLog, User)
from app.services.audit import audit

EXCERPT_CHARS = 4000
TEXT_PAGES = 5
CLOSED = ("completed", "cancelled")


def _now():
    return datetime.now(timezone.utc)


def norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# v4.1: also the short revision tags shop drawings really use in file names: "BR-105 R2", "BR-105_v3", "BR-105-REV.B", "BR-105 (2)".
# Safe even if a real drawing number ends like that ("FRAME-R2"): suggestions() also compares the WHOLE file name, so both readings match.
_REV_NAME = re.compile(r"(?i)(?:[ _\-]rev(?:ision)?[ _\-.]?([A-Z0-9]{1,3})|[ _\-](?:r|v|ver)[ _\-.]?(\d{1,2})|\s*\((\d{1,2})\))$")
_REV_TEXT = re.compile(r"(?i)\brev(?:ision)?\.?\s*[:\-]?\s*([A-Z0-9]{1,3})\b")
_THICK = re.compile(r"(?i)\b(\d{1,2}(?:\.\d{1,2})?)\s*mm\b")
_MATERIAL = re.compile(r"(?i)\b(SS\s?304|SS\s?316|SS\s?202|stainless steel|mild steel|MS|GI|aluminium|aluminum|brass|copper|CRCA|HR|CR)\b")


def read_pdf(path: Path) -> dict:
    """Returns page_count, text (first pages), error. Uses PyMuPDF (already a dependency)."""
    try:
        import fitz
        with fitz.open(path) as doc:
            pages = doc.page_count
            text = "\n".join(doc[i].get_text() for i in range(min(pages, TEXT_PAGES)))
        return {"page_count": pages, "text": text.strip(), "error": ""}
    except Exception as e:   # corrupt / encrypted / not a pdf: still indexed, flagged
        return {"page_count": 0, "text": "", "error": f"{type(e).__name__}: {str(e)[:120]}"}


def guess_metadata(filename: str, text: str) -> dict:
    """Heuristic only. Confidence: 0.9 filename stem also appears in the PDF text, 0.6 filename only, 0.2 nothing."""
    stem = Path(filename).stem
    rev = ""
    m = _REV_NAME.search(stem)
    number = stem
    if m:
        rev = (m.group(1) or m.group(2) or m.group(3) or "").upper()
        number = stem[:m.start()]
    number = number.strip(" _-")
    notes = []
    in_text = bool(number) and norm(number) in norm(text)
    if not rev:
        mt = _REV_TEXT.search(text or "")
        if mt:
            rev = mt.group(1).upper()
    conf = 0.9 if (number and in_text) else 0.6 if number else 0.2
    if not text:
        notes.append("no extractable text (scanned drawing? OCR is not available) - confirm manually")
        conf = min(conf, 0.5)
    meta = {"notes": notes}
    mm = _MATERIAL.search(text or "")
    if mm:
        meta["material_hint"] = mm.group(1).upper().replace(" ", "")
    mth = _THICK.search(text or "")
    if mth:
        meta["thickness_hint_mm"] = mth.group(1)
    return {"drawing_number": number[:100], "revision": rev[:30], "meta": meta, "confidence": conf}


def _apply_pdf(row: DrawingFile, full: Path):
    info = read_pdf(full)
    g = guess_metadata(row.filename, info["text"])
    row.page_count = info["page_count"]
    row.text_excerpt = info["text"][:EXCERPT_CHARS]
    row.has_text = bool(info["text"])
    row.drawing_number, row.revision = g["drawing_number"], g["revision"]
    row.meta = dict(g["meta"], **({"read_error": info["error"]} if info["error"] else {}))
    row.meta_confidence = 0.1 if info["error"] else g["confidence"]
    row.meta_confirmed = False


def scan_folder(db: Session, folder: DrawingFolder, user: User | None = None, full: bool = False) -> dict:
    """Index one folder. Safe by design: if the folder is unreachable nothing is marked missing."""
    rep = {"folder_id": folder.id, "new": 0, "modified": 0, "moved": 0, "missing": 0, "reappeared": 0,
           "duplicates": 0, "unchanged": 0, "unreadable": 0, "error": ""}
    root = Path(folder.path)
    if not root.is_dir():
        folder.last_scan_error = "Folder not found or not readable - nothing was marked missing"
        rep["error"] = folder.last_scan_error
        return rep
    now = _now()
    seen: set[int] = set()
    new_rows: list[DrawingFile] = []
    existing = {r.rel_path: r for r in db.scalars(select(DrawingFile).where(
        DrawingFile.folder_id == folder.id, DrawingFile.status.in_(("active", "missing"))))}
    missing_pool = {}
    for r in db.scalars(select(DrawingFile).where(DrawingFile.status == "missing")):
        missing_pool.setdefault(r.sha256, []).append(r)
    try:
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for fn in sorted(files):
                if not fn.lower().endswith(".pdf") or fn.startswith("."):
                    continue
                fp = Path(dirpath) / fn
                rel = fp.relative_to(root).as_posix()
                try:
                    st = fp.stat()
                except OSError:
                    continue
                row = existing.get(rel)
                if row and not full and row.size_bytes == st.st_size and row.mtime_ns == st.st_mtime_ns:
                    seen.add(row.id)
                    row.last_seen_at = now
                    if row.status == "missing":
                        row.status, row.missing_since = "active", None
                        rep["reappeared"] += 1
                    else:
                        rep["unchanged"] += 1
                    continue
                digest = sha256_of(fp)
                if row and row.sha256 == digest:           # touched but identical (or came back)
                    row.size_bytes, row.mtime_ns, row.last_seen_at = st.st_size, st.st_mtime_ns, now
                    if row.status == "missing":
                        row.status, row.missing_since = "active", None
                        rep["reappeared"] += 1
                    else:
                        rep["unchanged"] += 1
                    seen.add(row.id)
                    continue
                if row:                                    # same path, new content => NEW row, old one kept as history
                    new = DrawingFile(folder_id=folder.id, rel_path=rel, filename=fn, sha256=digest, size_bytes=st.st_size,
                                      mtime_ns=st.st_mtime_ns, first_seen_at=now, last_seen_at=now)
                    row.status = "replaced"
                    row.rel_path = f"{row.rel_path}#replaced-{int(now.timestamp())}"
                    db.flush()
                    _apply_pdf(new, fp)
                    db.add(new)
                    db.flush()
                    row.replaced_by_id = new.id
                    for link in db.scalars(select(ComponentDrawing).where(ComponentDrawing.drawing_file_id == row.id,
                                                                          ComponentDrawing.is_active)):
                        link.review_note = (f"File changed on disk on {now:%Y-%m-%d %H:%M}; new version indexed as "
                                            f"#{new.id}. An admin must confirm it before it replaces this drawing.")
                    seen.add(new.id)
                    rep["modified"] += 1
                    continue
                moved = missing_pool.get(digest)
                if moved:                                  # a missing file with identical content turned up elsewhere
                    r0 = moved.pop(0)
                    r0.folder_id, r0.rel_path, r0.filename = folder.id, rel, fn
                    r0.size_bytes, r0.mtime_ns, r0.last_seen_at = st.st_size, st.st_mtime_ns, now
                    r0.status, r0.missing_since = "active", None
                    seen.add(r0.id)
                    rep["moved"] += 1
                    continue
                new = DrawingFile(folder_id=folder.id, rel_path=rel, filename=fn, sha256=digest, size_bytes=st.st_size,
                                  mtime_ns=st.st_mtime_ns, first_seen_at=now, last_seen_at=now)
                dup = db.scalar(select(DrawingFile).where(DrawingFile.sha256 == digest, DrawingFile.status == "active")
                                .order_by(DrawingFile.id).limit(1))
                if dup:
                    new.duplicate_of_id = dup.id
                    rep["duplicates"] += 1
                _apply_pdf(new, fp)
                if new.meta.get("read_error"):
                    rep["unreadable"] += 1
                db.add(new)
                db.flush()
                seen.add(new.id)
                new_rows.append(new)
                rep["new"] += 1
    except OSError as e:
        folder.last_scan_error = f"Scan interrupted: {e}"[:300]
        rep["error"] = folder.last_scan_error
        return rep                                         # incomplete walk: never mark anything missing
    for r in existing.values():
        if r.id in seen or r.status != "active":
            continue
        # Same content now sits at a new path in this folder => the file was moved: keep the original identity
        # (id, links) and discard the row that this scan just created for it.
        twin = next((n for n in new_rows if n.sha256 == r.sha256), None)
        if twin:
            new_rows.remove(twin)
            fields = (twin.rel_path, twin.filename, twin.size_bytes, twin.mtime_ns)
            for other in db.scalars(select(DrawingFile).where(DrawingFile.duplicate_of_id == twin.id)):
                other.duplicate_of_id = r.id
            if twin.duplicate_of_id:
                rep["duplicates"] -= 1
            db.flush()
            db.delete(twin)          # row created moments ago by this scan; nothing can reference it
            db.flush()               # free the path before the original row takes it (unique index)
            r.rel_path, r.filename, r.size_bytes, r.mtime_ns = fields
            r.last_seen_at, r.status, r.missing_since = now, "active", None
            rep["new"] -= 1
            rep["moved"] += 1
            continue
        r.status, r.missing_since = "missing", now
        rep["missing"] += 1
    folder.last_scan_at, folder.last_scan_error = now, ""
    audit(db, user, "drawings.scan", "drawing_folder", folder.id, {k: v for k, v in rep.items() if isinstance(v, int) and v})
    if rep.get("new") or rep.get("moved") or rep.get("modified") or rep.get("changed") or rep.get("reappeared"):
        from app.services.order_drawings import auto_link_after_scan       # V4.2: new PDFs may complete an order's drawing list
        n = auto_link_after_scan(db, folder, user)
        if n:
            rep["auto_linked"] = n
    return rep


def scan_all(db: Session, user: User | None = None, full: bool = False, trigger: str = "scheduled") -> list[dict]:
    reports = [scan_folder(db, f, user, full) for f in db.scalars(select(DrawingFolder).where(DrawingFolder.is_active))]
    from app.services.drawing_library import record_scan
    record_scan(db, reports, trigger)
    return reports


def resolve_path(db: Session, f: DrawingFile) -> Path | None:
    """Absolute path of an indexed file, only if it is still inside its registered folder and exists."""
    folder = db.get(DrawingFolder, f.folder_id)
    if not folder:
        return None
    root = Path(folder.path).resolve()
    p = (root / f.rel_path.split("#replaced-")[0]).resolve()
    if not p.is_relative_to(root) or p.suffix.lower() != ".pdf" or not p.is_file():
        return None
    return p


def drawing_state(db: Session, comp: Component) -> dict:
    """What a worker needs to know: no drawing linked / file missing on the server / changed and awaiting approval / ok."""
    link = active_link(db, comp.id)
    if not link:
        return {"state": "no_drawing_linked", "message": "No drawing is linked to this component yet. Ask the admin."}
    f = db.get(DrawingFile, link.drawing_file_id)
    base = {"drawing_file_id": f.id, "drawing_number": f.drawing_number, "revision": f.revision, "pages": f.page_count,
            "link_id": link.id}
    if f.status == "missing" or resolve_path(db, f) is None:
        return {**base, "state": "missing_on_server",
                "message": "Drawing file is missing / not found on the server (moved, renamed or deleted). Tell the admin."}
    if f.status == "replaced" or link.review_note:
        return {**base, "state": "changed_pending_approval",
                "message": "This drawing file was changed on the server and the new version is not approved yet. "
                           "Check with the admin before relying on it."}
    return {**base, "state": "ok", "message": ""}


def suggestions(db: Session, comp: Component, limit: int = 8, order_id: int | None = None, scope: str = "order") -> list[dict]:
    """Candidate drawings for a component. Never links anything by itself. Drawings that sit in a folder registered for the
    component's order (or whose path contains the order number) are preferred; if exactly one distinct exact match exists there it
    counts as unique even when copies of the file exist elsewhere.

    V4.0: the folder hierarchy of library folders (company / product / variant, with administrator aliases) adds evidence. It can
    narrow several exact matches down to one, raises the score of name matches, and flags a drawing that sits in a *different known
    company's* folder (then it is never 'unique': an administrator must choose)."""
    from app.services import drawing_library as lib
    oid = order_id or comp.suborder.order_id
    scopes = order_scopes(db, oid)
    ofolders = {fid for fid, _ in scopes}
    onum = norm(comp.suborder.order.order_number)
    from app.services.order_drawings import clean_pdf_name, name_key
    pdf = clean_pdf_name(getattr(comp, "pdf_name", ""))
    keys = {k: v for k, v in (("pdf name", name_key(pdf)), ("drawing_number", norm(comp.drawing_number)),
                              ("part_number", norm(comp.part_number))) if v}
    amap = lib.alias_map(db)
    folders = {f.id: f for f in db.scalars(select(DrawingFolder))}
    cctx = lib.component_context(comp, amap)
    known = lib.known_company_keys(db, amap)
    linked = lib.active_link_counts(db)
    out = {}
    rows = db.scalars(select(DrawingFile).where(DrawingFile.status == "active")).all()
    if scopes and scope != "all":      # V4.2: the order has its own drawing folder(s): look only there (scope="all" widens it on request)
        rows = [f for f in rows if in_scopes(f, scopes)]
    for f in rows:
        fnum, fname = norm(f.drawing_number), norm(Path(f.filename).stem)
        reason, score = None, 0.0
        for label, k in keys.items():
            if k and (k == fnum or k == fname):
                reason, score = f"exact match on {label}", 1.0
                break
        if not reason and norm(comp.name) and len(norm(comp.name)) >= 4 and norm(comp.name) in fname:
            reason, score = "component name appears in file name", 0.4
        if reason:
            fctx = lib.file_context(f, folders.get(f.folder_id), amap)
            sig = lib.signals_for(fctx, cctx, amap, known)
            if score < 1.0:
                score = min(0.9, score + (0.2 if sig["company_match"] else 0) + (0.2 if sig["product_match"] else 0)
                            + (0.1 if sig["variant_match"] else 0))
            in_order = in_scopes(f, scopes) if scopes else (bool(onum) and onum in norm(f.rel_path))
            out[f.id] = {"drawing_file_id": f.id, "filename": f.filename, "drawing_number": f.drawing_number,
                         "revision": f.revision, "meta_confirmed": f.meta_confirmed, "reason": reason, "score": round(score, 2),
                         "duplicate_of_id": f.duplicate_of_id, "in_order_folder": in_order,
                         "company": fctx["company"], "product": fctx["product"], "variant": fctx["variant"], "folder": fctx["folder"],
                         "company_match": sig["company_match"], "company_mismatch": sig["company_mismatch"],
                         "product_match": sig["product_match"], "variant_match": sig["variant_match"],
                         "signals": sig["notes"] + ([f"already linked to {linked[f.id]} component(s)"] if linked.get(f.id) else [])}
    res = sorted(out.values(), key=lambda x: (-x["score"], not x["in_order_folder"], x["filename"]))[:limit]
    exact = [r for r in res if r["score"] == 1.0]
    scoped = [r for r in exact if r["in_order_folder"]] or exact       # prefer the order's own folder when it has an exact match
    sha = lambda rs: {db.get(DrawingFile, r["drawing_file_id"]).sha256 for r in rs}
    # Several different exact matches: narrow by company, then product, then variant evidence (only ever to a strictly smaller set).
    for flag in ("company_match", "product_match", "variant_match"):
        if len(sha(scoped)) > 1:
            narrowed = [r for r in scoped if r[flag]]
            if narrowed and len(sha(narrowed)) < len(sha(scoped)):
                scoped = narrowed
                for r in scoped:
                    r["signals"].append("chosen from several exact matches by " + flag.split("_")[0] + " folder")
    # Identical copies of one file are one drawing, not an ambiguity. A drawing from another known company's folder is never unique.
    distinct = sha(scoped)
    for r in res:
        r["unique_exact"] = len(distinct) == 1 and r["score"] == 1.0 and r in scoped and not r["company_mismatch"]
    res.sort(key=lambda r: (-r["score"], not r["unique_exact"], not r["in_order_folder"], not r["company_match"], r["filename"]))
    return res


def active_link(db: Session, component_id: int) -> ComponentDrawing | None:
    return db.scalar(select(ComponentDrawing).where(ComponentDrawing.component_id == component_id, ComponentDrawing.is_active))


def link_drawing(db: Session, user: User, comp: Component, f: DrawingFile, replace: bool = False, reason: str = ""):
    """Admin-confirmed link. An approved drawing is never silently replaced: replace=True + reason are required."""
    if f.status == "replaced":
        raise ValueError("That file version was replaced on disk; link the current version")
    cur = active_link(db, comp.id)
    if cur and cur.drawing_file_id == f.id:
        cur.review_note = ""
        return cur
    if cur:
        if not replace or not reason.strip():
            raise PermissionError("Component already has an approved drawing; pass replace=true and a reason to supersede it")
        cur.is_active, cur.superseded_at, cur.superseded_by = False, _now(), user.id
        db.flush()
    link = ComponentDrawing(component_id=comp.id, drawing_file_id=f.id, linked_by=user.id, reason=reason.strip())
    db.add(link)
    if f.revision and not comp.drawing_revision:
        pass   # component fields stay as imported from Excel; the vault never edits order data
    db.flush()
    audit(db, user, "drawings.link", "component", comp.id, {"file": f.id, "replaced": cur.drawing_file_id if cur else None,
                                                             "reason": reason.strip()})
    return link


def can_view_component_drawing(db: Session, user: User, comp: Component, perms: set[str]) -> bool:
    """Managers always. Workers when the part is theirs to work on: they lead or joined one of its tasks (shared work), worked on it
    before, or are eligible for one of its still-open stages (so a department colleague can open the drawing before joining)."""
    if perms & {"drawings.manage", "orders.write"}:
        return True
    from app.services import task_sharing as ts
    steps = db.scalars(select(ComponentProcess).where(ComponentProcess.component_id == comp.id)).all()
    ids = [s.id for s in steps]
    if any(s.status != "cancelled" and (s.assigned_user_id == user.id or ts.is_participant(db, s.id, user.id)) for s in steps):
        return True
    if ids and db.scalar(select(ProductionLog.id).where(ProductionLog.component_process_id.in_(ids),
                                                         ProductionLog.user_id == user.id).limit(1)):
        return True
    if "tasks.claim" in perms:
        # as before: a part with an open, unassigned step may be checked before claiming; v4.1 adds: ... or an open step of YOUR
        # department that someone else already leads (shared work), so a colleague never loses the drawing because the lead started first
        return any(s.is_enabled and s.status not in CLOSED and (s.assigned_user_id is None or ts.is_department_member(db, user, s)) for s in steps)
    return False


# ------------------------------------------------------------------------------------------------- v3.1 folder registration
_WIN_ABS = re.compile(r"^[A-Za-z]:[\\/]")


def path_key(path: str) -> str:
    """Comparison key: case-folded, forward slashes, no trailing slash (so D:\\Drawings\\ and d:/drawings are the same folder)."""
    return (path or "").replace("\\", "/").rstrip("/").lower()


def allowed_roots() -> list[str]:
    from app.core.config import get_settings
    return [r.strip() for r in get_settings().drawing_allowed_roots.split(";") if r.strip()]


def _inside(child: str, root: str) -> bool:
    c, r = path_key(os.path.realpath(child)), path_key(os.path.realpath(root))
    return c == r or c.startswith(r + "/")


def validate_folder_path(raw: str) -> str:
    """Normalise and vet a folder path typed by an administrator. Returns the resolved absolute path or raises ValueError with a
    message the user can act on. Rules: absolute path only, no '..' segments (directory traversal), no '~', must lie inside the
    approved server directories when DRAWING_ALLOWED_ROOTS is configured."""
    p = (raw or "").strip().strip('"')
    if len(p) < 2:
        raise ValueError("Enter the full path of the drawings folder")
    if any(seg == ".." for seg in re.split(r"[\\/]+", p)):
        raise ValueError("Paths containing '..' are not allowed")
    if p.startswith("~"):
        raise ValueError("Use the full path, not '~'")
    if os.name != "nt" and (_WIN_ABS.match(p) or p.startswith("\\\\")):
        raise ValueError("This server is not running on Windows, so a Windows / network-share path cannot be opened here. "
                         "Use a path that exists on the server computer")
    if not (os.path.isabs(p) or p.startswith("\\\\")):
        raise ValueError("Enter an absolute path (for example D:\\Factory\\Orders\\ABC\\Drawings)")
    resolved = os.path.realpath(os.path.normpath(p))
    roots = allowed_roots()
    if roots and not any(_inside(resolved, r) for r in roots):
        raise ValueError("This folder is outside the approved drawing directories configured by the owner (DRAWING_ALLOWED_ROOTS)")
    return resolved


def accessibility(path: str) -> dict:
    """Is the folder really there and readable? Bounded in time (a dead network share must not freeze the server).
    state: ok | missing | not_a_folder | unreadable | unavailable | empty"""
    import concurrent.futures
    from app.core.config import get_settings

    def probe() -> dict:
        if not os.path.exists(path):
            return {"state": "missing", "message": "Folder not found on the server (moved, renamed or deleted)", "pdf_count": 0}
        if not os.path.isdir(path):
            return {"state": "not_a_folder", "message": "That path is a file, not a folder", "pdf_count": 0}
        if not os.access(path, os.R_OK | os.X_OK):
            return {"state": "unreadable", "message": "The server has no permission to read this folder", "pdf_count": 0}
        n, other, total = 0, {}, 0
        try:
            for _d, _s, fs in os.walk(path):
                for f in fs:
                    if f.startswith("."):
                        continue
                    if f.lower().endswith(".pdf"):
                        n += 1
                    else:
                        total += 1
                        ext = os.path.splitext(f)[1].lower() or "(no extension)"
                        other[ext] = other.get(ext, 0) + 1
        except OSError as e:
            return {"state": "unreadable", "message": f"The folder cannot be read: {e.strerror or e}", "pdf_count": 0}
        if n:
            return {"state": "ok", "message": "", "pdf_count": n}
        seen = ", ".join(f"{c} x {e}" for e, c in sorted(other.items(), key=lambda kv: -kv[1])[:4])
        why = (f"The folder is readable but contains no PDF drawings. It holds {total} other file(s) ({seen}). Only .pdf files are indexed."
               if total else "The folder is readable but completely empty. Is this the right folder ON THE SERVER computer (not on another PC)?")
        return {"state": "empty", "message": why, "pdf_count": 0}

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    fut = ex.submit(probe)
    try:
        return fut.result(timeout=max(get_settings().drawing_check_timeout_s, 1))
    except concurrent.futures.TimeoutError:
        return {"state": "unavailable", "message": "The folder / network share did not answer in time (server or share offline?)", "pdf_count": 0}
    finally:
        ex.shutdown(wait=False)


def find_duplicate_folder(db: Session, resolved: str, exclude_id: int | None = None) -> str | None:
    """None when the folder is new; otherwise a sentence saying why it must not be registered again."""
    key = path_key(resolved)
    for f in db.scalars(select(DrawingFolder)):
        if f.id == exclude_id:
            continue
        fk = f.path_key or path_key(f.path)
        if fk == key:
            return "This folder is already registered" + ("" if f.is_active else " (deactivated - re-activate it instead)")
        if f.is_active and (key.startswith(fk + "/") or fk.startswith(key + "/")):
            return f"This folder overlaps the registered folder '{f.label or f.path}'; the same PDFs would be indexed twice"
    return None


def verify_folder(db: Session, folder: DrawingFolder) -> dict:
    acc = accessibility(folder.path)
    folder.verify_state, folder.last_verified_at = acc["state"], _now()
    if acc["state"] not in ("ok", "empty"):
        folder.last_scan_error = acc["message"]
    return acc


def order_scopes(db: Session, order_id: int) -> list[tuple[int, str]]:
    """V4.2: the (folder id, sub-folder) pairs that hold an order's drawings: folders registered for the order (old way) plus the
    folders chosen in the order (new way). sub-folder '' = the whole registered folder."""
    out = {(fid, "") for fid in db.scalars(select(DrawingFolder.id).where(DrawingFolder.order_id == order_id, DrawingFolder.is_active))}
    for fid, sub in db.execute(select(OrderDrawingFolder.folder_id, OrderDrawingFolder.subpath).join(
            DrawingFolder, DrawingFolder.id == OrderDrawingFolder.folder_id).where(
            OrderDrawingFolder.order_id == order_id, DrawingFolder.is_active)):
        out.add((fid, (sub or "").strip("/")))
    return sorted(out)


def in_scopes(f: DrawingFile, scopes: list[tuple[int, str]]) -> bool:
    rel = f.rel_path.split("#replaced-")[0].replace("\\", "/")
    return any(f.folder_id == fid and (not sub or path_key(rel).startswith(path_key(sub) + "/")) for fid, sub in scopes)


def order_folder_ids(db: Session, order_id: int) -> set[int]:
    return {fid for fid, _ in order_scopes(db, order_id)}


def order_availability(db: Session, order, managers: bool) -> dict:
    """Per part: ok / no_drawing_linked / missing_on_server / changed_pending_approval / choose (several candidates) / no_drawing_found.
    Never picks an uncertain match; candidates (and folder paths) are only returned to managers."""
    from app.models import Suborder
    comps = db.scalars(select(Component).join(Suborder).where(Suborder.order_id == order.id, Component.lifecycle != "cancelled")
                       .order_by(Component.id)).unique().all()
    folders = list(db.scalars(select(DrawingFolder).where(DrawingFolder.order_id == order.id, DrawingFolder.is_active)))
    parts, warnings = [], []
    counts = {"ok": 0, "problem": 0}
    for c in comps:
        st = drawing_state(db, c)
        state, cand = st["state"], []
        if state == "no_drawing_linked":
            cand = suggestions(db, c, order_id=order.id)
            exact = [x for x in cand if x["score"] == 1.0]
            state = "unique_match_available" if exact and exact[0]["unique_exact"] else "choose" if cand else "no_drawing_found"
        row = {"component_id": c.id, "part": c.drawing_number or c.part_number or c.name, "state": state, "message": st["message"]}
        if state == "choose":
            row["message"] = "Several drawings match. An authorised person must choose the correct one."
        elif state == "no_drawing_found":
            row["message"] = "No drawing was found for this part."
        elif state == "unique_match_available":
            row["message"] = "One exact match exists but is not linked yet."
        if managers and cand:
            row["candidates"] = cand
        parts.append(row)
        if state == "ok":
            counts["ok"] += 1
        else:
            counts["problem"] += 1
            warnings.append(f"{row['part']}: {row['message']}")
    fo = []
    for f in folders:
        acc = accessibility(f.path)
        if acc["state"] not in ("ok",):
            name = (f.label or f.path) if managers else (f.label or "of this order")
            warnings.append(f"Drawing folder {name} is not accessible: {acc['message']}")
        fo.append({"id": f.id, "label": f.label, "state": acc["state"], "message": acc["message"], "pdf_count": acc["pdf_count"],
                   **({"path": f.path} if managers else {})})
    return {"order_id": order.id, "order_number": order.order_number, "parts": parts, "ok": counts["ok"], "problems": counts["problem"],
            "total": len(parts), "folders": fo, "warnings": warnings}
