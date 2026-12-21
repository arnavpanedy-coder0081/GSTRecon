"""Application settings and audit log endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.models.entities import AppSetting, AuditLog
from app.schemas.dto import AuditLogOut, SettingsUpdate

router = APIRouter(prefix="/settings", tags=["Settings"])


def _get_settings_dict(db: Session) -> dict[str, object]:
    rows = db.query(AppSetting).all()
    raw = {r.key: r.value for r in rows}
    return {
        "currency": raw.get("currency", "INR"),
        "date_format": raw.get("date_format", "DD-MM-YYYY"),
        "theme": raw.get("theme", "light"),
        "privacy_mask_logs": raw.get("privacy_mask_logs", "true").lower() == "true",
        "auto_run_ocr": raw.get("auto_run_ocr", "true").lower() == "true",
        "skip_duplicate_imports": raw.get("skip_duplicate_imports", "true").lower() == "true",
        "storage_location": raw.get("storage_location") or str(settings.data_dir),
    }


@router.get("")
def read_settings(db: Session = Depends(get_db)):
    return _get_settings_dict(db)


@router.put("")
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db)):
    updates = payload.model_dump(exclude_unset=True)
    for key, val in updates.items():
        str_val = ("true" if val else "false") if isinstance(val, bool) else str(val)
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row:
            row.value = str_val
        else:
            db.add(AppSetting(key=key, value=str_val))
    db.commit()
    return _get_settings_dict(db)


@router.get("/audit-logs", response_model=list[AuditLogOut])
def read_audit_logs(
    business_id: Optional[int] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if business_id is not None:
        q = q.filter((AuditLog.business_id == business_id) | (AuditLog.business_id.is_(None)))
    return q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).all()
