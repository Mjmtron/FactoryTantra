"""v2.3 skills API: profiles, assessments, training, skill requirements, shared-task contributions, recommendations."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import current_user, has, require
from app.core.db import get_db
from app.models import AssignmentOverride, Process, ProcessSkillRequirement, TrainingRecord, User
from app.services import production as prod
from app.services import skills as sk

router = APIRouter(tags=["skills"])


def _see(user: User, uid: int) -> bool:
    return user.id == uid or has(user, "skills.assess") or has(user, "employees.read")


@router.get("/skills/me")
def my_skills(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return {"skills": sk.user_skills(db, user.id), "levels": [n for _, n in sk.LEVELS]}


@router.get("/skills/users/{uid}")
def user_skills(uid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    if not _see(user, uid):
        raise HTTPException(403, "You can only see your own skill profile")
    return {"skills": sk.user_skills(db, uid)}


class AssessIn(BaseModel):
    user_id: int
    process_id: int
    score: int = Field(ge=0, le=100)
    kind: str = "practical"
    note: str = ""


@router.post("/skills/assessments", status_code=201)
def assess(body: AssessIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("skills.assess"))):
    return sk.assess(db, user, body.user_id, body.process_id, body.score, body.kind, body.note)


@router.get("/skills/assessments/{uid}")
def assessments(uid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    if not _see(user, uid):
        raise HTTPException(403, "You can only see your own assessments")
    from app.models import SkillAssessment
    rows = db.scalars(select(SkillAssessment).where(SkillAssessment.user_id == uid).order_by(SkillAssessment.id.desc())).all()
    return [{k: getattr(a, k) for k in ("id", "process_id", "assessor_id", "score", "kind", "rating_before",
                                        "rating_after", "note", "created_at")} for a in rows]


@router.get("/skills/recommendations")
def recommendations(db: Session = Depends(get_db, scope="function"), user: User = Depends(require("skills.assess"))):
    return {"generated": True, "note": "System-generated suggestions, not measured facts.",
            "items": sk.recommendations(db)}


# ---- requirements
class ReqIn(BaseModel):
    min_rating: int = Field(ge=0, le=100)
    restricted: bool = False


@router.get("/skills/requirements")
def requirements(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    rows = db.scalars(select(ProcessSkillRequirement)).all()
    return [{"process_id": r.process_id, "min_rating": r.min_rating, "restricted": r.restricted} for r in rows]


@router.put("/skills/requirements/{process_id}")
def put_requirement(process_id: int, body: ReqIn, db: Session = Depends(get_db, scope="function"),
                    user: User = Depends(require("workflow.configure"))):
    return sk.set_requirement(db, user, process_id, body.min_rating, body.restricted)


@router.get("/skills/overrides")
def overrides(db: Session = Depends(get_db, scope="function"), user: User = Depends(require("tasks.assign"))):
    rows = db.scalars(select(AssignmentOverride).order_by(AssignmentOverride.id.desc()).limit(200)).all()
    return [{k: getattr(o, k) for k in ("id", "component_process_id", "assignee_id", "manager_id", "assignee_rating",
                                        "required_rating", "restricted", "reason", "created_at")} for o in rows]


# ---- training
class TrainingIn(BaseModel):
    user_id: int
    title: str = Field(min_length=2, max_length=200)
    process_id: int | None = None
    trainer_id: int | None = None
    completed: bool = False
    note: str = ""


def _train_out(t: TrainingRecord) -> dict:
    return {k: getattr(t, k) for k in ("id", "user_id", "process_id", "title", "trainer_id", "status", "completed_at",
                                       "note", "created_at")}


@router.post("/training", status_code=201)
def add_training(body: TrainingIn, db: Session = Depends(get_db, scope="function"),
                 user: User = Depends(require("skills.assess"))):
    return _train_out(sk.add_training(db, user, body.user_id, body.title, body.process_id, body.trainer_id,
                                      body.completed, body.note))


@router.post("/training/{tid}/complete")
def complete_training(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("skills.assess"))):
    return _train_out(sk.complete_training(db, user, tid))


@router.get("/training/users/{uid}")
def training_history(uid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    if not _see(user, uid):
        raise HTTPException(403, "You can only see your own training history")
    rows = db.scalars(select(TrainingRecord).where(TrainingRecord.user_id == uid).order_by(TrainingRecord.id.desc())).all()
    return [_train_out(t) for t in rows]


# ---- shared-task contributions
class ContribItem(BaseModel):
    user_id: int
    share_pct: int
    role: str = ""


class ContribIn(BaseModel):
    contributions: list[ContribItem]


@router.put("/tasks/{tid}/contributions")
def set_contributions(tid: int, body: ContribIn, db: Session = Depends(get_db, scope="function"),
                      user: User = Depends(require("skills.assess"))):
    step = prod.get_step_locked(db, tid)
    return {"contributions": sk.set_contributions(db, user, step, [c.model_dump() for c in body.contributions])}


@router.get("/tasks/{tid}/contributions")
def get_contributions(tid: int, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return {"contributions": sk.contributions(db, tid)}
