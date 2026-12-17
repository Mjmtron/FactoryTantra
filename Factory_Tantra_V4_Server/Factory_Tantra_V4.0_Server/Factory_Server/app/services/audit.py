from sqlalchemy.orm import Session
from app.models import AuditLog, User


def audit(db: Session, user: User | None, action: str, entity: str, entity_id="", detail: dict | None = None):
    db.add(AuditLog(user_id=user.id if user else None, action=action, entity=entity,
                    entity_id=str(entity_id), detail=detail or {}))
