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
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.models import (Component, ComponentDrawing, ComponentProcess, DrawingFile, DrawingFolder, ProductionLog, User)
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


_REV_NAME = re.compile(r"(?i)[ _\-]rev(?:ision)?[ _\-.]?([A-Z0-9]{1,3})$")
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
        rev = m.group(1).upper()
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
    return rep


def scan_all(db: Session, user: User | None = None, full: bool = False) -> list[dict]:
    return [scan_folder(db, f, user, full) for f in db.scalars(select(DrawingFolder).where(DrawingFolder.is_active))]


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


def suggestions(db: Session, comp: Component, limit: int = 8) -> list[dict]:
    """Candidate drawings for a component. Never links anything by itself."""
    keys = {k: norm(v) for k, v in (("drawing_number", comp.drawing_number), ("part_number", comp.part_number)) if norm(v)}
    out = {}
    rows = db.scalars(select(DrawingFile).where(DrawingFile.status == "active")).all()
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
            out[f.id] = {"drawing_file_id": f.id, "filename": f.filename, "drawing_number": f.drawing_number,
                         "revision": f.revision, "meta_confirmed": f.meta_confirmed, "reason": reason, "score": score,
                         "duplicate_of_id": f.duplicate_of_id}
    res = sorted(out.values(), key=lambda x: (-x["score"], x["filename"]))[:limit]
    exact = [r for r in res if r["score"] == 1.0]
    # Identical copies of one file are one drawing, not an ambiguity.
    distinct = {db.get(DrawingFile, r["drawing_file_id"]).sha256 for r in exact}
    for r in res:
        r["unique_exact"] = len(distinct) == 1 and r["score"] == 1.0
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
    """Managers always; workers when the part is on their plate: assigned to them, worked on by them before,
    or an open unassigned step they are allowed to claim (so they can check the part before claiming)."""
    if perms & {"drawings.manage", "orders.write"}:
        return True
    steps = db.scalars(select(ComponentProcess).where(ComponentProcess.component_id == comp.id)).all()
    ids = [s.id for s in steps]
    if any(s.assigned_user_id == user.id and s.status != "cancelled" for s in steps):
        return True
    if ids and db.scalar(select(ProductionLog.id).where(ProductionLog.component_process_id.in_(ids),
                                                         ProductionLog.user_id == user.id).limit(1)):
        return True
    if "tasks.claim" in perms and any(s.is_enabled and s.assigned_user_id is None and s.status not in CLOSED for s in steps):
        return True
    return False
