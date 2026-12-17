"""Skill progression, assessments, training, skill-gated assignment and shared-task contributions.

Skill rating (0-100) per employee per process. XP never feeds it directly. Inputs:
  * verified production quality (EMA), weighted by task complexity and batch size - capped at AUTO_CAP until a
    practical/supervisor assessment exists (so nobody becomes 'Expert' from output alone);
  * assessments by someone with skills.assess (append-only);
  * completed training (small, capped bump)."""
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import (AssignmentOverride, Employee, Process, ProcessSkillRequirement, SkillAssessment,
                        SkillProfile, TaskContribution, TrainingRecord, User)
from app.services.audit import audit
from app.core.permissions import NON_FLOOR_ROLES

AUTO_CAP = 70.0            # highest rating production alone can reach
BASE_ALPHA = 0.03          # EMA step; + 0.01 x complexity
QUALITY_ALPHA = 0.2
TRAINING_BUMP = 3.0
MIN_SAMPLES = 5            # fewer verified updates than this = "insufficient data"
LEVELS = ((20, "Beginner"), (40, "Developing"), (60, "Intermediate"), (80, "Advanced"), (101, "Expert"))
STRUGGLING_RATING, STRUGGLING_QUALITY, READY_RATING, REFRESHER_DAYS = 30.0, 0.7, 75.0, 90


def level_for_rating(r: float) -> str:
    for top, name in LEVELS:
        if r < top:
            return name
    return "Expert"


def _now():
    return datetime.now(timezone.utc)


def profile(db: Session, user_id: int, process_id: int, create: bool = False) -> SkillProfile | None:
    p = db.get(SkillProfile, (user_id, process_id))
    if p is None and create:
        p = SkillProfile(user_id=user_id, process_id=process_id, rating=0.0, samples=0)
        db.add(p)
        db.flush()
    return p


def rating_of(db: Session, user_id: int, process_id: int) -> float:
    p = db.get(SkillProfile, (user_id, process_id))
    return p.rating if p else 0.0


def all_ratings(db: Session) -> dict[tuple[int, int], float]:
    return {(r.user_id, r.process_id): r.rating for r in db.scalars(select(SkillProfile))}


# ----------------------------------------------------------------------------- production feed
def record_production(db: Session, user_id: int, process_id: int, complexity: int, good: int, rejected: int,
                      rework: int) -> None:
    if good + rejected <= 0:
        return
    u = db.get(User, user_id)
    if u is None or u.role.name in NON_FLOOR_ROLES:
        return
    first_pass_good = max(good - max(rework, 0), 0)
    q = first_pass_good / (good + rejected)
    p = profile(db, user_id, process_id, create=True)
    weight = min(1.0, (good + rejected) / 5)
    alpha = (BASE_ALPHA + 0.01 * max(complexity, 1)) * weight
    new = p.rating + alpha * (100.0 * q - p.rating)
    if p.last_assessed_at is None:
        new = min(new, max(AUTO_CAP, p.rating))      # never lowers a rating just because of the cap
    p.rating = round(max(0.0, min(100.0, new)), 2)
    p.quality_ema = q if p.quality_ema is None else round(p.quality_ema + QUALITY_ALPHA * (q - p.quality_ema), 4)
    p.samples += 1
    p.last_activity_at = _now()
    p.updated_at = _now()


# ----------------------------------------------------------------------------- assessments / training
def assess(db: Session, assessor: User, user_id: int, process_id: int, score: int, kind: str, note: str = "") -> dict:
    if kind not in ("practical", "supervisor"):
        raise HTTPException(422, "kind must be practical or supervisor")
    if not 0 <= score <= 100:
        raise HTTPException(422, "score must be 0..100")
    if user_id == assessor.id:
        raise HTTPException(403, "You cannot assess your own skills")
    target = db.get(User, user_id)
    if target is None or not target.is_active or target.role.name in NON_FLOOR_ROLES:
        raise HTTPException(404, "Employee not found")
    if db.get(Process, process_id) is None:
        raise HTTPException(404, "Process not found")
    p = profile(db, user_id, process_id, create=True)
    before = p.rating
    w = 0.8 if p.samples < MIN_SAMPLES else 0.6
    p.rating = round(w * score + (1 - w) * before, 1)
    p.last_assessed_at = _now()
    p.updated_at = _now()
    db.add(SkillAssessment(user_id=user_id, process_id=process_id, assessor_id=assessor.id, score=score, kind=kind,
                           rating_before=before, rating_after=p.rating, note=note.strip()))
    audit(db, assessor, "skill.assess", "users", user_id,
          {"process_id": process_id, "score": score, "before": before, "after": p.rating})
    return skill_row(db, p)


def add_training(db: Session, actor: User, user_id: int, title: str, process_id: int | None, trainer_id: int | None,
                 completed: bool, note: str = "") -> TrainingRecord:
    target = db.get(User, user_id)
    if target is None or not target.is_active or target.role.name in NON_FLOOR_ROLES:
        raise HTTPException(404, "Employee not found")
    if process_id is not None and db.get(Process, process_id) is None:
        raise HTTPException(404, "Process not found")
    if trainer_id is not None and (db.get(User, trainer_id) is None or trainer_id == user_id):
        raise HTTPException(422, "Trainer must be a different, existing user")
    t = TrainingRecord(user_id=user_id, process_id=process_id, title=title.strip(), trainer_id=trainer_id,
                       status="completed" if completed else "planned", completed_at=_now() if completed else None,
                       note=note.strip(), created_by=actor.id)
    db.add(t)
    db.flush()
    if completed and process_id is not None:
        _training_bump(db, t)
    audit(db, actor, "training.add", "users", user_id, {"training_id": t.id, "title": t.title, "completed": completed})
    return t


def complete_training(db: Session, actor: User, training_id: int) -> TrainingRecord:
    t = db.get(TrainingRecord, training_id)
    if t is None:
        raise HTTPException(404, "Training record not found")
    if t.status == "completed":
        raise HTTPException(409, "Already completed")
    t.status, t.completed_at = "completed", _now()
    if t.process_id is not None:
        _training_bump(db, t)
    audit(db, actor, "training.complete", "users", t.user_id, {"training_id": t.id})
    return t


def _training_bump(db: Session, t: TrainingRecord) -> None:
    p = profile(db, t.user_id, t.process_id, create=True)
    cap = 100.0 if p.last_assessed_at else AUTO_CAP
    p.rating = round(min(max(p.rating, 0.0) + TRAINING_BUMP, max(cap, p.rating)), 2)
    p.updated_at = _now()


# ----------------------------------------------------------------------------- requirements + assignment
def get_requirement(db: Session, process_id: int) -> ProcessSkillRequirement | None:
    return db.get(ProcessSkillRequirement, process_id)


def set_requirement(db: Session, actor: User, process_id: int, min_rating: int, restricted: bool) -> dict:
    if db.get(Process, process_id) is None:
        raise HTTPException(404, "Process not found")
    if not 0 <= min_rating <= 100:
        raise HTTPException(422, "min_rating must be 0..100")
    r = get_requirement(db, process_id)
    old = {"min_rating": r.min_rating, "restricted": r.restricted} if r else None
    if r is None:
        r = ProcessSkillRequirement(process_id=process_id)
        db.add(r)
    r.min_rating, r.restricted, r.updated_by, r.updated_at = min_rating, restricted, actor.id, _now()
    db.flush()
    audit(db, actor, "skill.requirement", "processes", process_id,
          {"old": old, "new": {"min_rating": min_rating, "restricted": restricted}})
    return {"process_id": process_id, "min_rating": min_rating, "restricted": restricted}


def check_assignment(db: Session, step, assignee: User, actor: User, override_reason: str | None) -> dict | None:
    """Manual assignment: restricted work below the bar needs a recorded reason; softer gaps just warn."""
    req = get_requirement(db, step.process_id)
    if req is None or (req.min_rating <= 0 and not req.restricted):
        return None
    rating = rating_of(db, assignee.id, step.process_id)
    if rating >= req.min_rating:
        return None
    info = {"assignee_rating": rating, "required_rating": req.min_rating, "restricted": req.restricted}
    reason = (override_reason or "").strip()
    if req.restricted and len(reason) < 5:
        raise HTTPException(409, f"'{step.process.name}' is restricted work (needs skill {req.min_rating}, "
                                 f"{assignee.full_name} has {rating:g}). A manager override_reason is required.")
    if reason:
        db.add(AssignmentOverride(component_process_id=step.id, assignee_id=assignee.id, manager_id=actor.id,
                                  assignee_rating=rating, required_rating=req.min_rating, restricted=req.restricted,
                                  reason=reason))
        audit(db, actor, "assign.skill_override", "component_process", step.id, {**info, "reason": reason})
        return {**info, "override_recorded": True}
    return {**info, "warning": "Below the recommended skill level for this process"}


def check_claim(db: Session, step, user: User) -> None:
    req = get_requirement(db, step.process_id)
    if req and req.restricted and rating_of(db, user.id, step.process_id) < req.min_rating:
        raise HTTPException(403, f"'{step.process.name}' needs skill level {req.min_rating} - ask a manager "
                                 "about training or an assessment")


# ----------------------------------------------------------------------------- shared task contributions
def set_contributions(db: Session, actor: User, step, items: list[dict]) -> list[dict]:
    if not items:
        raise HTTPException(422, "At least one contributor is required")
    ids = [i["user_id"] for i in items]
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "A person can appear only once")
    if any(not 1 <= int(i["share_pct"]) <= 100 for i in items) or sum(int(i["share_pct"]) for i in items) != 100:
        raise HTTPException(422, "Each share must be 1..100 and the shares must add up to 100")
    for uid in ids:
        u = db.get(User, uid)
        if u is None or not u.is_active or u.role.name in NON_FLOOR_ROLES:
            raise HTTPException(422, f"User {uid} cannot be a contributor")
    old = db.scalars(select(TaskContribution).where(TaskContribution.component_process_id == step.id,
                                                    TaskContribution.status == "active")).all()
    for o in old:
        o.status = "superseded"
    db.flush()
    for i in items:
        db.add(TaskContribution(component_process_id=step.id, user_id=i["user_id"], share_pct=int(i["share_pct"]),
                                role=(i.get("role") or "")[:60], created_by=actor.id))
    db.flush()
    audit(db, actor, "contribution.set", "component_process", step.id,
          {"old": [(o.user_id, o.share_pct) for o in old], "new": [(i["user_id"], i["share_pct"]) for i in items]})
    return contributions(db, step.id)


def contributions(db: Session, step_id: int) -> list[dict]:
    rows = db.scalars(select(TaskContribution).where(TaskContribution.component_process_id == step_id,
                                                     TaskContribution.status == "active")
                      .order_by(TaskContribution.id)).all()
    return [{"user_id": r.user_id, "share_pct": r.share_pct, "role": r.role} for r in rows]


def contribution_shares(db: Session, step_id: int) -> list[tuple[int, int]]:
    return [(c["user_id"], c["share_pct"]) for c in contributions(db, step_id)]


def split_amount(total: int, shares: list[tuple[int, int]]) -> dict[int, int]:
    """Largest-remainder split: the parts always add up to `total` exactly."""
    raw = {uid: total * pct / 100 for uid, pct in shares}
    out = {uid: int(v) for uid, v in raw.items()}
    left = total - sum(out.values())
    for uid in sorted(raw, key=lambda k: (-(raw[k] - out[k]), k))[:left]:
        out[uid] += 1
    return out


# ----------------------------------------------------------------------------- views + recommendations
def skill_row(db: Session, p: SkillProfile) -> dict:
    proc = db.get(Process, p.process_id)
    return {"process_id": p.process_id, "process": proc.name if proc else "", "rating": round(p.rating, 1),
            "level": level_for_rating(p.rating), "samples": p.samples,
            "quality": None if p.quality_ema is None else round(p.quality_ema, 3),
            "verified": p.last_assessed_at is not None, "last_assessed_at": p.last_assessed_at,
            "last_activity_at": p.last_activity_at,
            "enough_data": p.samples >= MIN_SAMPLES or p.last_assessed_at is not None}


def user_skills(db: Session, user_id: int) -> list[dict]:
    rows = db.scalars(select(SkillProfile).where(SkillProfile.user_id == user_id)).all()
    return sorted((skill_row(db, p) for p in rows), key=lambda r: -r["rating"])


def recommendations(db: Session) -> list[dict]:
    """System-generated suggestions (NOT measured facts). Each carries the evidence it is based on."""
    out = []
    cutoff = _now() - timedelta(days=REFRESHER_DAYS)
    q = (select(SkillProfile, User).join(User, User.id == SkillProfile.user_id)
         .where(User.is_active.is_(True)).order_by(SkillProfile.user_id, SkillProfile.process_id))
    for p, u in db.execute(q):
        if u.role.name in NON_FLOOR_ROLES:
            continue
        row = skill_row(db, p)
        base = {"user_id": u.id, "user": u.full_name, "process_id": p.process_id, "process": row["process"],
                "evidence": {"rating": row["rating"], "samples": p.samples, "quality": row["quality"]}}
        if p.samples >= MIN_SAMPLES and p.rating < STRUGGLING_RATING and (p.quality_ema or 1) < STRUGGLING_QUALITY:
            out.append({**base, "kind": "needs_training",
                        "message": f"{u.full_name} may benefit from {row['process']} training (recent quality below target)."})
        if p.rating >= READY_RATING and p.last_assessed_at is not None:
            out.append({**base, "kind": "ready_for_advanced",
                        "message": f"{u.full_name} looks ready for more advanced {row['process']} work."})
        if p.rating >= 40 and p.last_activity_at is not None and p.last_activity_at < cutoff:
            out.append({**base, "kind": "refresher",
                        "message": f"{u.full_name} has not done {row['process']} for {REFRESHER_DAYS}+ days - consider a refresher."})
        if not row["enough_data"]:
            out.append({**base, "kind": "insufficient_data",
                        "message": f"Not enough verified work or assessments to judge {u.full_name}'s {row['process']} skill."})
    return out
