"""Secure attachment upload/download: extension allow-list, size cap, magic-byte check, random stored names."""
import uuid
from pathlib import Path
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import has, require
from app.core.config import get_settings
from app.core.db import get_db
from app.models import Attachment, Component, ComponentProcess, Machine, Order, User
from app.services.audit import audit

router = APIRouter(prefix="/attachments", tags=["files"])
OWNERS = {"order": Order, "component": Component, "component_process": ComponentProcess, "machine": Machine}
# v4.3: the type a download is served with comes from the STORED extension, never from the uploader's Content-Type header
# (an uploader could label a .txt as text/html and get script run in an admin's browser). Everything else is a plain download.
SAFE_TYPES = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
              ".txt": "text/plain; charset=utf-8", ".csv": "text/csv; charset=utf-8"}
MAGIC = {".pdf": b"%PDF", ".png": b"\x89PNG", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".xlsx": b"PK"}


def _dir() -> Path:
    p = Path(get_settings().storage_dir) / "attachments"
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.post("", status_code=201)
async def upload(owner_type: str = Form(...), owner_id: int = Form(...), file: UploadFile = File(...),
                 db: Session = Depends(get_db, scope="function"), user: User = Depends(require("orders.read"))):
    if owner_type not in OWNERS:
        raise HTTPException(422, f"owner_type must be one of {sorted(OWNERS)}")
    owner = db.get(OWNERS[owner_type], owner_id)
    if not owner:
        raise HTTPException(404, f"{owner_type} not found")
    allowed = (has(user, "orders.write") or
               (owner_type == "component_process" and owner.assigned_user_id == user.id))
    if not allowed:
        raise HTTPException(403, "You may not attach files here")
    s = get_settings()
    ext = Path(file.filename or "").suffix.lower()
    if ext not in s.allowed_upload_ext.split(","):
        raise HTTPException(415, f"File type {ext or '(none)'} not allowed")
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File larger than {s.max_upload_mb} MB")
    if not data:
        raise HTTPException(422, "Empty file")
    if ext in MAGIC and not data.startswith(MAGIC[ext]):
        raise HTTPException(415, "File content does not match its extension")
    stored = f"{uuid.uuid4().hex}{ext}"          # never trust or reuse the client's file name on disk
    (_dir() / stored).write_bytes(data)
    a = Attachment(owner_type=owner_type, owner_id=owner_id, filename=Path(file.filename).name[:255],
                   stored_name=stored, content_type=file.content_type or "", size_bytes=len(data), uploaded_by=user.id)
    db.add(a)
    db.flush()
    audit(db, user, "attachment.upload", owner_type, owner_id, {"file": a.filename})
    return {"id": a.id, "filename": a.filename, "size_bytes": a.size_bytes}


@router.get("")
def list_attachments(owner_type: str, owner_id: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    rows = db.scalars(select(Attachment).where(Attachment.owner_type == owner_type, Attachment.owner_id == owner_id))
    return [{"id": a.id, "filename": a.filename, "size_bytes": a.size_bytes, "created_at": a.created_at} for a in rows]


@router.get("/{aid}/download")
def download(aid: int, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.read"))):
    a = db.get(Attachment, aid)
    path = _dir() / a.stored_name if a else None
    if not a or not path.exists():
        raise HTTPException(404, "File not found")
    ext = Path(a.stored_name).suffix.lower()
    return FileResponse(path, filename=a.filename, media_type=SAFE_TYPES.get(ext, "application/octet-stream"),
                        headers={"Content-Security-Policy": "sandbox; default-src 'none'", "X-Content-Type-Options": "nosniff"})


@router.delete("/{aid}", status_code=204)
def delete(aid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("orders.write"))):
    a = db.get(Attachment, aid)
    if not a:
        raise HTTPException(404, "File not found")
    (_dir() / a.stored_name).unlink(missing_ok=True)
    audit(db, user, "attachment.delete", a.owner_type, a.owner_id, {"file": a.filename})
    db.delete(a)
