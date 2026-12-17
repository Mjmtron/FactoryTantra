"""Drawing Vault API. Workers only ever see drawings through components they may work on; server file paths are
visible to drawings.manage holders only. Every failure to serve a drawing says WHY (not linked / missing / changed)."""
import os
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.api.deps import current_user, has, require
from app.core.db import get_db
from app.models import Component, ComponentDrawing, ComponentProcess, DrawingFile, DrawingFolder, Order, Suborder, User
from app.services import drawings as svc
from app.services import order_drawings as od
from app.services.drawings import norm
from app.services.audit import audit

router = APIRouter(prefix="/drawings", tags=["drawings"])
M = "drawings.manage"


def _perms(user: User) -> set[str]:
    return {p.code for p in user.role.permissions}


def _file_dict(f: DrawingFile, admin: bool = True) -> dict:
    d = {"id": f.id, "filename": f.filename, "drawing_number": f.drawing_number, "revision": f.revision, "status": f.status,
         "pages": f.page_count, "has_text": f.has_text, "meta": f.meta, "meta_confidence": f.meta_confidence,
         "meta_confirmed": f.meta_confirmed, "needs_confirmation": not f.meta_confirmed, "size_bytes": f.size_bytes,
         "sha256": f.sha256, "duplicate_of_id": f.duplicate_of_id, "replaced_by_id": f.replaced_by_id,
         "first_seen_at": f.first_seen_at, "last_seen_at": f.last_seen_at, "missing_since": f.missing_since}
    if admin:
        d["rel_path"], d["folder_id"] = f.rel_path.split("#replaced-")[0], f.folder_id
    return d


def _serve(path: Path, name: str, headers: dict | None = None):
    return FileResponse(path, media_type="application/pdf", filename=name, content_disposition_type="inline", headers=headers)


# ---- folders -------------------------------------------------------------------------------------------------
class FolderIn(BaseModel):
    path: str = Field(min_length=2, max_length=1000)
    label: str = Field(default="", max_length=200)
    order_id: int | None = None


class FolderPatch(BaseModel):
    path: str | None = Field(default=None, min_length=2, max_length=1000)
    label: str | None = Field(default=None, max_length=200)
    order_id: int | None = None          # send null to detach; omit to leave unchanged
    is_active: bool | None = None


def _folder_out(db: Session, f: DrawingFolder, counts: dict | None = None) -> dict:
    o = db.get(Order, f.order_id) if f.order_id else None
    return {"id": f.id, "path": f.path, "label": f.label, "is_active": f.is_active, "order_id": f.order_id,
            "order_number": o.order_number if o else None, "last_scan_at": f.last_scan_at, "last_scan_error": f.last_scan_error,
            "verify_state": f.verify_state, "last_verified_at": f.last_verified_at, "exists_now": os.path.isdir(f.path),
            "files": (counts or {}).get(f.id, 0)}


def _check_order(db: Session, order_id: int | None):
    if order_id is not None and not db.get(Order, order_id):
        raise HTTPException(422, "Order not found")


@router.get("/folders")
def folders(order_id: int | None = None, db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    from sqlalchemy import func
    counts = dict(db.execute(select(DrawingFile.folder_id, func.count()).where(DrawingFile.status == "active").group_by(DrawingFile.folder_id)).all())
    q = select(DrawingFolder).order_by(DrawingFolder.id)
    if order_id is not None:
        q = q.where(DrawingFolder.order_id == order_id)
    return [_folder_out(db, f, counts) for f in db.scalars(q)]


@router.get("/folders/policy")
def folder_policy(_=Depends(require(M))):
    roots = svc.allowed_roots()
    return {"restricted": bool(roots), "approved_roots": roots,
            "note": "" if roots else "Any folder on the server can be registered. Set DRAWING_ALLOWED_ROOTS in .env to restrict it."}


@router.post("/folders", status_code=201)
def add_folder(body: FolderIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    try:
        path = svc.validate_folder_path(body.path)
    except ValueError as e:
        raise HTTPException(422, str(e))
    acc = svc.accessibility(path)
    if acc["state"] not in ("ok", "empty"):
        raise HTTPException(422, acc["message"])
    key = svc.path_key(path)
    gone = next((x for x in db.scalars(select(DrawingFolder).where(DrawingFolder.is_active.is_(False)))
                 if (x.path_key or svc.path_key(x.path)) == key), None)
    if gone:        # v4.1: registering a folder that was earlier removed brings it back (its indexed drawings and links were kept)
        _check_order(db, body.order_id)
        gone.is_active, gone.path_key, gone.path = True, key, path
        gone.label = body.label.strip() or gone.label
        gone.order_id = body.order_id if body.order_id is not None else gone.order_id
        gone.verify_state, gone.last_verified_at = acc["state"], svc._now()
        audit(db, user, "drawings.folder_reactivate", "drawing_folder", gone.id, {"path": path})
        db.flush()
        return {**_folder_out(db, gone), "access": acc, "reactivated": True}
    dup = svc.find_duplicate_folder(db, path)
    if dup:
        raise HTTPException(409, dup)
    _check_order(db, body.order_id)
    f = DrawingFolder(path=path, path_key=svc.path_key(path), label=body.label.strip(), order_id=body.order_id, created_by=user.id,
                      verify_state=acc["state"], last_verified_at=svc._now())
    db.add(f)
    db.flush()
    audit(db, user, "drawings.folder_add", "drawing_folder", f.id, {"path": path, "order_id": body.order_id})
    return {**_folder_out(db, f), "access": acc}


@router.patch("/folders/{fid}")
def edit_folder(fid: int, body: FolderPatch, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    f = db.get(DrawingFolder, fid)
    if not f:
        raise HTTPException(404, "Folder not found")
    fields = body.model_fields_set
    old = {"path": f.path, "order_id": f.order_id, "label": f.label}
    rescanned = None
    if body.path is not None and body.path.strip():
        try:
            path = svc.validate_folder_path(body.path)
        except ValueError as e:
            raise HTTPException(422, str(e))
        if svc.path_key(path) != (f.path_key or svc.path_key(f.path)):
            acc = svc.accessibility(path)
            if acc["state"] not in ("ok", "empty"):
                raise HTTPException(422, acc["message"])
            dup = svc.find_duplicate_folder(db, path, exclude_id=f.id)
            if dup:
                raise HTTPException(409, dup)
            f.path, f.path_key = path, svc.path_key(path)
            db.flush()
            rescanned = svc.scan_folder(db, f, user)       # renamed / moved folder: identical files keep their identity and links
    if body.label is not None:
        f.label = body.label.strip()
    if "order_id" in fields:
        _check_order(db, body.order_id)
        f.order_id = body.order_id
    if body.is_active is not None:
        f.is_active = body.is_active
    audit(db, user, "drawings.folder_edit", "drawing_folder", f.id, {"old": old, "new": {"path": f.path, "order_id": f.order_id, "label": f.label}})
    return {**_folder_out(db, f), "rescan": rescanned}


@router.post("/folders/{fid}/verify")
def verify_folder(fid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    f = db.get(DrawingFolder, fid)
    if not f:
        raise HTTPException(404, "Folder not found")
    acc = svc.verify_folder(db, f)
    return {**_folder_out(db, f), "access": acc}


@router.delete("/folders/{fid}", status_code=204)
def deactivate_folder(fid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    f = db.get(DrawingFolder, fid)
    if not f:
        raise HTTPException(404, "Folder not found")
    f.is_active = False          # indexed rows and links stay; nothing is deleted
    audit(db, user, "drawings.folder_deactivate", "drawing_folder", fid, {"path": f.path})


# ---- V4.0 library: browser, aliases, status ------------------------------------------------------------------
@router.get("/browse")
def browse_library(path: str = "", db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    """Server-side folder picker. Lists sub-folders only, and only inside DRAWING_ALLOWED_ROOTS."""
    from app.services import drawing_library as lib
    try:
        return lib.browse(db, path)
    except lib.BrowseError as e:
        raise HTTPException(e.status, e.message)


class AliasIn(BaseModel):
    kind: str = Field(max_length=10)
    alias: str = Field(min_length=1, max_length=300)
    canonical: str = Field(min_length=1, max_length=300)


class AliasPatch(BaseModel):
    alias: str | None = Field(default=None, min_length=1, max_length=300)
    canonical: str | None = Field(default=None, min_length=1, max_length=300)


def _alias_out(a) -> dict:
    return {"id": a.id, "kind": a.kind, "alias": a.alias, "canonical": a.canonical, "created_at": a.created_at}


@router.get("/aliases")
def list_aliases(kind: str | None = None, db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    from app.models import DrawingAlias
    q = select(DrawingAlias).order_by(DrawingAlias.kind, DrawingAlias.canonical, DrawingAlias.alias)
    if kind:
        q = q.where(DrawingAlias.kind == kind)
    return [_alias_out(a) for a in db.scalars(q)]


@router.post("/aliases", status_code=201)
def add_alias(body: AliasIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    from app.models import DrawingAlias
    from app.services import drawing_library as lib
    try:
        ak, ck = lib.validate_alias(db, body.kind, body.alias, body.canonical)
    except ValueError as e:
        raise HTTPException(409 if ("already" in str(e) or "itself an alias" in str(e)) else 422, str(e))
    a = DrawingAlias(kind=body.kind, alias=body.alias.strip(), alias_key=ak, canonical=body.canonical.strip(), canonical_key=ck, created_by=user.id)
    db.add(a)
    db.flush()
    audit(db, user, "drawings.alias_add", "drawing_alias", a.id, {"kind": a.kind, "alias": a.alias, "canonical": a.canonical})
    return _alias_out(a)


@router.patch("/aliases/{aid}")
def edit_alias(aid: int, body: AliasPatch, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    from app.models import DrawingAlias
    from app.services import drawing_library as lib
    a = db.get(DrawingAlias, aid)
    if not a:
        raise HTTPException(404, "Alias not found")
    alias, canonical = body.alias or a.alias, body.canonical or a.canonical
    try:
        ak, ck = lib.validate_alias(db, a.kind, alias, canonical, exclude_id=a.id)
    except ValueError as e:
        raise HTTPException(409 if ("already" in str(e) or "itself an alias" in str(e)) else 422, str(e))
    old = {"alias": a.alias, "canonical": a.canonical}
    a.alias, a.alias_key, a.canonical, a.canonical_key = alias.strip(), ak, canonical.strip(), ck
    audit(db, user, "drawings.alias_edit", "drawing_alias", a.id, {"from": old, "to": {"alias": a.alias, "canonical": a.canonical}})
    return _alias_out(a)


@router.delete("/aliases/{aid}", status_code=204)
def delete_alias(aid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    """Removing an alias only changes future matching. Existing approved links are never touched."""
    from app.models import DrawingAlias
    a = db.get(DrawingAlias, aid)
    if not a:
        raise HTTPException(404, "Alias not found")
    audit(db, user, "drawings.alias_delete", "drawing_alias", a.id, {"kind": a.kind, "alias": a.alias, "canonical": a.canonical})
    db.delete(a)


@router.get("/library/names")
def library_names(kind: str = "company", db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    """Folder names found in the registered library folders, with file counts and whether an alias or a known identity covers them -
    the administrator's worklist for mapping folder names to company / product / variant identities."""
    from collections import Counter
    from app.services import drawing_library as lib
    if kind not in lib.KINDS:
        raise HTTPException(422, "kind must be company, product or variant")
    amap = lib.alias_map(db)
    known = lib.known_company_keys(db, amap) if kind == "company" else {ck for (kd, _ak), ck in amap.items() if kd == kind}
    folders = {f.id: f for f in db.scalars(select(DrawingFolder).where(DrawingFolder.order_id.is_(None)))}
    names: Counter = Counter()
    for fid, rel in db.execute(select(DrawingFile.folder_id, DrawingFile.rel_path).where(DrawingFile.status == "active")):
        if fid in folders:
            n = lib.hierarchy(rel)[kind]
            if n:
                names[n] += 1
    out = []
    for n, c in sorted(names.items(), key=lambda x: x[0].lower()):
        k = norm(n)
        out.append({"name": n, "files": c, "alias_of": next((a for (kd, ak), a in amap.items() if kd == kind and ak == k), None),
                    "mapped": (kind, k) in amap or k in known})
    return out


@router.get("/library/status")
def library_status(db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    from app.services import drawing_library as lib
    return lib.library_status(db)


@router.get("/library/unmatched")
def library_unmatched(limit: int = 100, offset: int = 0, db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    """Indexed drawings that are not linked to any component yet (the 'unmatched drawing' warning list)."""
    from app.services import drawing_library as lib
    linked = select(ComponentDrawing.drawing_file_id).where(ComponentDrawing.is_active)
    rows = db.scalars(select(DrawingFile).where(DrawingFile.status == "active", DrawingFile.duplicate_of_id.is_(None), DrawingFile.id.not_in(linked))
                      .order_by(DrawingFile.rel_path).limit(min(limit, 500)).offset(offset)).all()
    amap = lib.alias_map(db)
    folders = {f.id: f for f in db.scalars(select(DrawingFolder))}
    out = []
    for f in rows:
        c = lib.file_context(f, folders.get(f.folder_id), amap)
        out.append({**_file_dict(f), "company": c["company"], "product": c["product"], "variant": c["variant"], "folder": c["folder"]})
    return out


# ---- V4.2 order drawing manifest -----------------------------------------------------------------------------
class OrderFolderIn(BaseModel):
    path: str = Field(min_length=2, max_length=1000)
    label: str = Field(default="", max_length=200)


class MatchIn(BaseModel):
    include_probable: bool = False      # also link parts with ONE likely file (same drawing, other revision/spelling)
    rescan: bool = True                 # re-read the order's folders first, so PDFs added meanwhile are seen


def _order(db: Session, oid: int) -> Order:
    order = db.get(Order, oid)
    if not order:
        raise HTTPException(404, "Order not found")
    return order


@router.get("/orders/{oid}/manifest")
def order_manifest(oid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    """The order's drawing list (from the Excel 'pdf name' column) against the PDFs in its drawing folder(s): which parts are linked,
    which have an exact / probable / ambiguous match, which PDFs are missing, and which PDFs in the folder nothing asks for."""
    return od.manifest(db, _order(db, oid))


@router.put("/orders/{oid}/folder")
def set_order_folder(oid: int, body: OrderFolderIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    """Choose the folder (inside the approved root) that holds this order's PDFs - at any time, before or after production starts.
    The folder is scanned straight away and exact matches are linked."""
    order = _order(db, oid)
    try:
        att = od.attach_folder(db, user, order, body.path, body.label)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {**att, "manifest": od.manifest(db, order)}


@router.delete("/orders/{oid}/folder")
def remove_order_folder(oid: int, folder_id: int, subpath: str = "", db: Session = Depends(get_db, scope="function"),
                        user: User = Depends(require(M))):
    """Stop using a folder for this order. Drawings already linked to parts stay linked; nothing is deleted."""
    order = _order(db, oid)
    if not od.detach_folder(db, user, order, folder_id, subpath):
        raise HTTPException(404, "This folder is not attached to the order")
    return od.manifest(db, order)


@router.post("/orders/{oid}/match")
def match_order(oid: int, body: MatchIn | None = None, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    """Re-scan the order's folders, link every part with an exact name match (and, when asked, the single probable ones), report the rest."""
    body = body or MatchIn()
    order = _order(db, oid)
    scopes = svc.order_scopes(db, oid)
    if not scopes:
        raise HTTPException(422, "Choose this order's drawing folder first")
    if body.rescan:
        for fid in {fid for fid, _ in scopes}:
            f = db.get(DrawingFolder, fid)
            if f and f.is_active:
                svc.scan_folder(db, f, user)
    linked = od.auto_link_order(db, user, order, include_probable=body.include_probable)
    return {"linked": linked, "manifest": od.manifest(db, order)}


@router.get("/orders/{oid}/availability")
def order_availability(oid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("orders.read"))):
    """Drawing availability of every part of an order. Workers get states and plain messages only (never server paths or
    candidate lists); administrators also get the candidates they must choose from."""
    order = db.get(Order, oid)
    if not order:
        raise HTTPException(404, "Order not found")
    return svc.order_availability(db, order, bool(_perms(user) & {M, "orders.write"}))


@router.post("/scan")
def scan(folder_id: int | None = None, full: bool = False, db: Session = Depends(get_db, scope="function"),
         user: User = Depends(require(M))):
    if folder_id:
        f = db.get(DrawingFolder, folder_id)
        if not f or not f.is_active:
            raise HTTPException(404, "Folder not found")
        rep = [svc.scan_folder(db, f, user, full)]
        from app.services.drawing_library import record_scan
        record_scan(db, rep, "manual")
        return rep
    return svc.scan_all(db, user, full, trigger="manual")


# ---- search / metadata ---------------------------------------------------------------------------------------
@router.get("")
def search(q: str = "", status: str = "active", material: str = "", thickness: str = "", unconfirmed: bool = False,
           limit: int = 50, offset: int = 0, db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    st = select(DrawingFile).where(DrawingFile.status == status) if status != "all" else select(DrawingFile)
    if q.strip():
        like = f"%{q.strip()}%"
        st = st.where(or_(DrawingFile.filename.ilike(like), DrawingFile.drawing_number.ilike(like),
                          DrawingFile.text_excerpt.ilike(like), DrawingFile.rel_path.ilike(like)))
    if material:
        st = st.where(DrawingFile.meta["material_hint"].astext.ilike(f"%{material}%"))
    if thickness:
        st = st.where(DrawingFile.meta["thickness_hint_mm"].astext == thickness)
    if unconfirmed:
        st = st.where(DrawingFile.meta_confirmed.is_(False))
    rows = db.scalars(st.order_by(DrawingFile.filename).limit(min(limit, 200)).offset(offset)).all()
    return [_file_dict(f) for f in rows]


class MetaIn(BaseModel):
    drawing_number: str | None = Field(default=None, max_length=100)
    revision: str | None = Field(default=None, max_length=30)
    confirm: bool = True


@router.patch("/{did}/metadata")
def confirm_meta(did: int, body: MetaIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    f = db.get(DrawingFile, did)
    if not f:
        raise HTTPException(404, "Drawing not found")
    old = {"drawing_number": f.drawing_number, "revision": f.revision}
    if body.drawing_number is not None:
        f.drawing_number = body.drawing_number.strip()
    if body.revision is not None:
        f.revision = body.revision.strip().upper()
    f.meta_confirmed, f.confirmed_by = body.confirm, user.id
    audit(db, user, "drawings.metadata", "drawing_file", did, {"old": old, "new": {"drawing_number": f.drawing_number, "revision": f.revision}})
    return _file_dict(f)


# ---- links ---------------------------------------------------------------------------------------------------
class LinkIn(BaseModel):
    component_id: int
    drawing_file_id: int
    replace: bool = False
    reason: str = ""


@router.post("/links", status_code=201)
def link(body: LinkIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    comp, f = db.get(Component, body.component_id), db.get(DrawingFile, body.drawing_file_id)
    if not comp or not f:
        raise HTTPException(404, "Component or drawing not found")
    try:
        l = svc.link_drawing(db, user, comp, f, body.replace, body.reason)
    except PermissionError as e:
        raise HTTPException(409, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"link_id": l.id, "component_id": comp.id, "drawing_file_id": f.id}


@router.delete("/links/{lid}", status_code=204)
def unlink(lid: int, reason: str = "", db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    l = db.get(ComponentDrawing, lid)
    if not l or not l.is_active:
        raise HTTPException(404, "Active link not found")
    if not reason.strip():
        raise HTTPException(422, "A reason is required")
    l.is_active, l.superseded_at, l.superseded_by = False, svc._now(), user.id
    audit(db, user, "drawings.unlink", "component", l.component_id, {"file": l.drawing_file_id, "reason": reason})


@router.get("/components/{cid}/suggestions")
def comp_suggestions(cid: int, scope: str = "order", db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    """scope=order (default): only the order's drawing folder(s) when it has any; scope=all: every registered folder."""
    comp = db.get(Component, cid)
    if not comp:
        raise HTTPException(404, "Component not found")
    return svc.suggestions(db, comp, scope=scope)


@router.get("/orders/{oid}/suggestions")
def order_suggestions(oid: int, scope: str = "order", db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    """Per component: linked / unique match / several matches (admin must choose) / no drawing found."""
    order = db.get(Order, oid)
    if not order:
        raise HTTPException(404, "Order not found")
    comps = db.scalars(select(Component).join(Suborder).where(Suborder.order_id == oid).order_by(Component.id)).all()
    out = []
    for c in comps:
        cur = svc.active_link(db, c.id)
        sug = [] if cur else svc.suggestions(db, c, scope=scope)
        exact = [s for s in sug if s["score"] == 1.0]
        status = ("linked" if cur else "unique_match" if exact and exact[0]["unique_exact"] else
                  "choose" if sug else "no_drawing_found")
        out.append({"component_id": c.id, "name": c.name, "drawing_number": c.drawing_number, "status": status,
                    "candidates": sug})
    return out


@router.post("/orders/{oid}/link-unique")
def link_unique(oid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require(M))):
    """Admin-triggered: links only components with exactly one exact match (identical copies count as one).
    Everything uncertain is left for the admin to choose."""
    linked, skipped = [], []
    for item in order_suggestions(oid, "order", db, user):
        if item["status"] == "unique_match":
            svc.link_drawing(db, user, db.get(Component, item["component_id"]),
                             db.get(DrawingFile, item["candidates"][0]["drawing_file_id"]), reason="bulk unique exact match")
            linked.append(item["component_id"])
        elif item["status"] != "linked":
            skipped.append({"component_id": item["component_id"], "status": item["status"]})
    return {"linked": linked, "needs_admin_choice": skipped}


# ---- worker-facing -------------------------------------------------------------------------------------------
@router.get("/my-tasks")
def my_tasks(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    """My open steps (led OR joined - shared work) with the drawing state of each part (for the Worker Mode task list)."""
    from app.models.production import TaskParticipant
    joined = select(TaskParticipant.component_process_id).where(TaskParticipant.user_id == user.id)
    rows = db.scalars(select(ComponentProcess).where(or_(ComponentProcess.assigned_user_id == user.id, ComponentProcess.id.in_(joined)),
                                                     ComponentProcess.is_enabled.is_(True),
                                                     ComponentProcess.status.notin_(svc.CLOSED))).all()
    out = []
    for s in rows:
        st = svc.drawing_state(db, s.component)
        out.append({"step_id": s.id, "component_id": s.component_id, "component": s.component.name,
                    "process": s.process.name, "drawing_state": st["state"], "drawing_number": st.get("drawing_number", ""),
                    "revision": st.get("revision", ""), "message": st["message"]})
    return out


def _component_or_403(db, user, cid):
    comp = db.get(Component, cid)
    if not comp:
        raise HTTPException(404, "Component not found")
    if not svc.can_view_component_drawing(db, user, comp, _perms(user)):
        raise HTTPException(403, "This part is not on your task list")
    return comp


@router.get("/components/{cid}")
def component_drawing(cid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    comp = _component_or_403(db, user, cid)
    st = svc.drawing_state(db, comp)
    out = {"component_id": cid, **st}
    if _perms(user) & {M, "orders.write"}:
        hist = db.scalars(select(ComponentDrawing).where(ComponentDrawing.component_id == cid).order_by(ComponentDrawing.id)).all()
        out["history"] = [{"link_id": h.id, "drawing_file_id": h.drawing_file_id, "is_active": h.is_active,
                           "linked_at": h.linked_at, "superseded_at": h.superseded_at, "reason": h.reason,
                           "review_note": h.review_note} for h in hist]
    return out


@router.get("/components/{cid}/file")
def component_drawing_file(cid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    comp = _component_or_403(db, user, cid)
    st = svc.drawing_state(db, comp)
    if st["state"] in ("no_drawing_linked", "missing_on_server"):
        raise HTTPException(404, st["message"], headers={"X-Drawing-State": st["state"]})
    f = db.get(DrawingFile, st["drawing_file_id"])
    return _serve(svc.resolve_path(db, f), f.filename, {"X-Drawing-State": st["state"]})


@router.get("/{did}/file")
def drawing_file(did: int, db: Session = Depends(get_db, scope="function"), _=Depends(require(M))):
    f = db.get(DrawingFile, did)
    if not f:
        raise HTTPException(404, "Drawing not found in the index")
    p = svc.resolve_path(db, f)
    if not p:
        raise HTTPException(404, "Drawing file is missing / not found on the server", headers={"X-Drawing-State": "missing_on_server"})
    return _serve(p, f.filename)


# ---- vault viewer for phones: pages rendered by the server (no PDF library needed in the app) -------------------------
def _vault_pdf(db: Session, user: User, cid: int):
    """(path, file row, state) for the component's active drawing, or an HTTP error that says exactly why not."""
    comp = _component_or_403(db, user, cid)
    st = svc.drawing_state(db, comp)
    if st["state"] in ("no_drawing_linked", "missing_on_server"):
        raise HTTPException(404, st["message"], headers={"X-Drawing-State": st["state"]})
    f = db.get(DrawingFile, st["drawing_file_id"])
    return svc.resolve_path(db, f), f, st


@router.get("/components/{cid}/info")
def vault_info(cid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    import fitz
    path, f, st = _vault_pdf(db, user, cid)
    try:
        with fitz.open(path) as doc:
            sizes = [[round(pg.rect.width), round(pg.rect.height)] for pg in doc][:200]
            pages = doc.page_count
    except Exception:
        raise HTTPException(422, "This PDF cannot be read (damaged or password protected). Tell the admin.")
    return {"component_id": cid, "filename": f.filename, "drawing_number": f.drawing_number, "revision": f.revision, "pages": pages,
            "page_sizes": sizes, "state": st["state"], "message": st["message"]}


@router.get("/components/{cid}/page/{n}.png")
def vault_page(cid: int, n: int, scale: float = Query(1.5, ge=0.2, le=4.0), rotate: int = Query(0), thumb: bool = False,
               db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    import fitz
    if rotate not in (0, 90, 180, 270):
        raise HTTPException(422, "rotate must be 0, 90, 180 or 270")
    path, f, st = _vault_pdf(db, user, cid)
    with fitz.open(path) as doc:
        if not 1 <= n <= doc.page_count:
            raise HTTPException(404, f"Page {n} does not exist (1-{doc.page_count})")
        z = 0.25 if thumb else scale
        pix = doc[n - 1].get_pixmap(matrix=fitz.Matrix(z, z).prerotate(rotate), alpha=False)
        return Response(pix.tobytes("png"), media_type="image/png", headers={"X-Drawing-State": st["state"]})


@router.get("/components/{cid}/search")
def vault_search(cid: int, q: str = Query(min_length=1, max_length=80), db: Session = Depends(get_db, scope="function"),
                 user: User = Depends(current_user)):
    """Pages of the drawing that contain the text (vector PDFs only; scanned drawings have no text layer)."""
    import fitz
    path, f, st = _vault_pdf(db, user, cid)
    hits = []
    with fitz.open(path) as doc:
        for i, pg in enumerate(doc, start=1):
            n = len(pg.search_for(q))
            if n:
                hits.append({"page": i, "matches": n})
    return {"query": q, "pages": hits, "has_text_layer": f.has_text,
            "note": "" if f.has_text else "This drawing is a scan without a text layer, so text search cannot find anything."}
