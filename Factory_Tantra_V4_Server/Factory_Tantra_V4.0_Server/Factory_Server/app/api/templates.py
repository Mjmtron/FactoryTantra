"""Manufacturing process templates (e.g. 'MS Fabricated Product': Laser Cutting, Bending, Welding, Grinding, Painting, Inspection)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.deps import current_user, require
from app.core.db import get_db
from app.models import Process, ProcessTemplate, ProcessTemplateStep, User
from app.services.audit import audit

router = APIRouter(prefix="/process-templates", tags=["process-templates"])


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    process_ids: list[int] = Field(min_length=1, max_length=40)   # in manufacturing order


class TemplatePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    process_ids: list[int] | None = Field(default=None, min_length=1, max_length=40)
    is_active: bool | None = None


def _out(db: Session, t: ProcessTemplate) -> dict:
    rows = db.execute(select(ProcessTemplateStep, Process).join(Process, Process.id == ProcessTemplateStep.process_id)
                      .where(ProcessTemplateStep.template_id == t.id).order_by(ProcessTemplateStep.sequence)).all()
    return {"id": t.id, "name": t.name, "description": t.description, "is_active": t.is_active,
            "steps": [{"sequence": s.sequence, "process_id": p.id, "process": p.name, "is_final": p.is_final} for s, p in rows]}


def _validate(db: Session, ids: list[int]) -> None:
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "A process can appear only once in a template")
    procs = {p.id: p for p in db.scalars(select(Process).where(Process.id.in_(ids), Process.is_enabled.is_(True)))}
    if set(ids) - set(procs):
        raise HTTPException(422, f"Unknown or disabled process id(s): {sorted(set(ids) - set(procs))}")
    if not procs[ids[-1]].is_final:   # production is only counted at a final stage, so a template must end in one
        raise HTTPException(422, f"The last process of a template must be a final stage ('{procs[ids[-1]].name}' is not final)")


def _set_steps(db: Session, t: ProcessTemplate, ids: list[int]) -> None:
    for s in db.scalars(select(ProcessTemplateStep).where(ProcessTemplateStep.template_id == t.id)):
        db.delete(s)
    db.flush()
    for i, pid in enumerate(ids, start=1):
        db.add(ProcessTemplateStep(template_id=t.id, process_id=pid, sequence=i * 10))
    db.flush()


@router.get("")
def list_templates(include_inactive: bool = False, db: Session = Depends(get_db, scope="function"), _=Depends(current_user)):
    q = select(ProcessTemplate).order_by(ProcessTemplate.name)
    if not include_inactive:
        q = q.where(ProcessTemplate.is_active.is_(True))
    return [_out(db, t) for t in db.scalars(q)]


@router.post("", status_code=201)
def create_template(body: TemplateIn, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    if db.scalar(select(ProcessTemplate).where(func.lower(ProcessTemplate.name) == body.name.lower())):
        raise HTTPException(409, "A template with that name already exists")
    _validate(db, body.process_ids)
    t = ProcessTemplate(name=body.name, description=body.description)
    db.add(t)
    db.flush()
    _set_steps(db, t, body.process_ids)
    audit(db, u, "template.create", "process_template", t.id, {"name": t.name, "processes": body.process_ids})
    return _out(db, t)


@router.patch("/{tid}")
def update_template(tid: int, body: TemplatePatch, db: Session = Depends(get_db, scope="function"), u: User = Depends(require("orders.write"))):
    """Edits only change the template. Components that already used it keep their own steps and history."""
    t = db.get(ProcessTemplate, tid)
    if not t:
        raise HTTPException(404, "Template not found")
    d = body.model_dump(exclude_unset=True)
    if "name" in d and db.scalar(select(ProcessTemplate).where(func.lower(ProcessTemplate.name) == d["name"].lower(), ProcessTemplate.id != tid)):
        raise HTTPException(409, "Another template has that name")
    if d.get("process_ids"):
        _validate(db, d["process_ids"])
        _set_steps(db, t, d.pop("process_ids"))
    d.pop("process_ids", None)
    for k, v in d.items():
        setattr(t, k, v)
    audit(db, u, "template.update", "process_template", t.id, body.model_dump(exclude_unset=True))
    return _out(db, t)
