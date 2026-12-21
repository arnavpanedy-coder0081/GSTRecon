"""Application audit logging helper."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.logging_config import mask_sensitive
from app.models.entities import AuditLog


def log_audit(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    business_id: int | None = None,
    details: str | None = None,
) -> None:
    entry = AuditLog(
        business_id=business_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=mask_sensitive(details)[:4000] if details else None,
    )
    db.add(entry)
