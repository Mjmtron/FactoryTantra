"""v2.3 performance evaluation, achievements, leaderboards and the intelligence dashboard."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import current_user, has, require
from app.core.db import get_db
from app.models import Achievement, User, UserAchievement
from app.services import intelligence, performance as perf
from app.core.permissions import NON_FLOOR_ROLES

router = APIRouter(tags=["performance"])


def _days(d: int) -> int:
    return max(1, min(d, 366))


@router.get("/performance/me")
def my_performance(days: int = 30, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    if user.role.name in NON_FLOOR_ROLES:
        raise HTTPException(404, "The owner has no performance record")
    return perf.user_performance(db, user.id, _days(days))


@router.get("/performance/users/{uid}")
def user_performance(uid: int, days: int = 30, db: Session = Depends(get_db, scope="function"),
                     user: User = Depends(current_user)):
    if uid != user.id and not has(user, "reports.read"):
        raise HTTPException(403, "You can only see your own performance record")
    return perf.user_performance(db, uid, _days(days))


@router.get("/achievements/me")
def my_achievements(db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    earned = {a.achievement_id: a.earned_at for a in db.scalars(select(UserAchievement).where(UserAchievement.user_id == user.id))}
    return [{"code": a.code, "title": a.title, "description": a.description, "xp_reward": a.xp_reward,
             "earned": a.id in earned, "earned_at": earned.get(a.id)} for a in db.scalars(select(Achievement).order_by(Achievement.id))]


@router.post("/achievements/evaluate")
def evaluate(days: int = 30, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("xp.adjust"))):
    return {"awarded": perf.evaluate_achievements(db, user, _days(days))}


class AwardIn(BaseModel):
    user_id: int
    code: str
    reason: str


@router.post("/achievements/award")
def award(body: AwardIn, db: Session = Depends(get_db, scope="function"), user: User = Depends(require("xp.adjust"))):
    return {"awarded": perf.award_manual(db, user, body.user_id, body.code, body.reason)}


@router.get("/leaderboards")
def leaderboards(days: int = 30, db: Session = Depends(get_db, scope="function"), user: User = Depends(current_user)):
    return perf.leaderboards(db, _days(days))


@router.get("/dashboard/intelligence")
def intelligence_dashboard(days: int = 30, db: Session = Depends(get_db, scope="function"),
                           user: User = Depends(require("dashboard.owner"))):
    return intelligence.build(db, _days(days))
