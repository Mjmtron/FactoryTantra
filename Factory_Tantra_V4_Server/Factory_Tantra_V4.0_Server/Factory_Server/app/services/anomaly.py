"""Anomaly flags: record-only. They raise a question for a human; nothing here changes XP or blocks work."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models import AnomalyRecord, ProductionCorrection, ProductionLog

HIGH_REJECTION_RATE = 0.30     # rejected / (good + rejected)
HIGH_REJECTION_MIN_PIECES = 10
REPEAT_WINDOW_MIN = 10
SPIKE_FACTOR = 5               # one update larger than 5x the person's recent average for this step type
SPIKE_MIN = 20
SPIKE_HISTORY = 5
CORRECTION_LIMIT_7D = 3


def _flag(db: Session, kind: str, log: ProductionLog, message: str, details: dict, severity="info"):
    db.add(AnomalyRecord(kind=kind, severity=severity, user_id=log.user_id, production_log_id=log.id,
                         component_process_id=log.component_process_id, message=message, details=details))


def check_update(db: Session, log: ProductionLog, required: int) -> list[str]:
    """Runs after a production log is written. Returns the kinds flagged (for tests / API warnings)."""
    kinds: list[str] = []
    good, bad = log.completed_delta, log.rejected_delta
    if good > 0 or bad > 0:
        prev = db.scalar(select(ProductionLog).where(
            ProductionLog.component_process_id == log.component_process_id, ProductionLog.user_id == log.user_id,
            ProductionLog.id < log.id, ProductionLog.completed_delta == good, ProductionLog.rejected_delta == bad,
            ProductionLog.created_at >= datetime.now(timezone.utc) - timedelta(minutes=REPEAT_WINDOW_MIN))
            .order_by(ProductionLog.id.desc()).limit(1))
        if prev:
            _flag(db, "repeated_identical", log,
                  f"Same update ({good} good / {bad} rejected) entered twice within {REPEAT_WINDOW_MIN} minutes - "
                  "possible double entry.", {"previous_log_id": prev.id})
            kinds.append("repeated_identical")
    if good + bad >= HIGH_REJECTION_MIN_PIECES and bad / (good + bad) > HIGH_REJECTION_RATE:
        _flag(db, "high_rejection", log, f"{bad} of {good + bad} pieces rejected in one update.",
              {"rate": round(bad / (good + bad), 3)}, "warning")
        kinds.append("high_rejection")
    if good >= SPIKE_MIN:
        hist = db.scalars(select(ProductionLog.completed_delta).where(
            ProductionLog.user_id == log.user_id, ProductionLog.id < log.id, ProductionLog.completed_delta > 0)
            .order_by(ProductionLog.id.desc()).limit(SPIKE_HISTORY)).all()
        if len(hist) >= SPIKE_HISTORY and good > SPIKE_FACTOR * (sum(hist) / len(hist)):
            _flag(db, "output_spike", log, f"{good} pieces in one update is far above this person's recent updates.",
                  {"recent_average": round(sum(hist) / len(hist), 1)})
            kinds.append("output_spike")
    return kinds


def check_corrections(db: Session, user_id: int, log: ProductionLog | None = None) -> bool:
    n = db.scalar(select(func.count()).select_from(ProductionCorrection).where(
        ProductionCorrection.original_user_id == user_id,
        ProductionCorrection.created_at >= datetime.now(timezone.utc) - timedelta(days=7))) or 0
    if n >= CORRECTION_LIMIT_7D:
        open_flag = db.scalar(select(AnomalyRecord).where(
            AnomalyRecord.kind == "frequent_corrections", AnomalyRecord.user_id == user_id,
            AnomalyRecord.status == "open"))
        if not open_flag:
            db.add(AnomalyRecord(kind="frequent_corrections", user_id=user_id,
                                 production_log_id=log.id if log else None,
                                 message=f"{n} corrections of this person's entries in 7 days. This may point to "
                                         "unclear instructions or screens rather than carelessness.",
                                 details={"count": n}))
            return True
    return False
