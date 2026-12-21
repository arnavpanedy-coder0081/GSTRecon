"""Reconciliation reporting & export endpoints (PDF, CSV, Excel XLSX)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import resolve_safe_path, sanitize_filename
from app.database.session import get_db
from app.models.entities import ReportRecord
from app.reporting.csv_exporter import export_csv_report
from app.reporting.excel_exporter import export_excel_report
from app.reporting.pdf_exporter import export_pdf_report
from app.reporting.report_data import build_report_data
from app.schemas.dto import ReportExportRequest, ReportRecordOut
from app.services.audit_service import log_audit

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/summary")
def report_summary(
    business_id: int = Query(...),
    period_start: Optional[date] = Query(default=None),
    period_end: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        return build_report_data(db, business_id, period_start, period_end)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _export_report(
    fmt: str,
    payload: ReportExportRequest,
    db: Session,
):
    try:
        data = build_report_data(db, payload.business_id, payload.period_start, payload.period_end)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    biz_slug = sanitize_filename(data["business"]["name"], "business").lower()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    ext = {"pdf": "pdf", "csv": "csv", "excel": "xlsx"}[fmt]
    media_types = {
        "pdf": "application/pdf",
        "csv": "text/csv",
        "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    filename = f"gstrecon_{biz_slug}_{stamp}.{ext}"
    output_path = resolve_safe_path(settings.reports_dir, filename)

    if fmt == "pdf":
        export_pdf_report(data, output_path)
    elif fmt == "csv":
        export_csv_report(data, output_path)
    else:
        export_excel_report(data, output_path)

    rec = ReportRecord(
        business_id=payload.business_id,
        report_type=fmt.upper(),
        filename=filename,
        file_path=str(output_path),
        period_start=payload.period_start,
        period_end=payload.period_end,
    )
    db.add(rec)
    log_audit(
        db,
        business_id=payload.business_id,
        action="REPORT_EXPORTED",
        entity_type="report",
        details=f"Exported {fmt.upper()} report: {filename}",
    )
    db.commit()

    return FileResponse(
        path=str(output_path),
        media_type=media_types[fmt],
        filename=filename,
    )


@router.post("/export/pdf")
def export_pdf(payload: ReportExportRequest, db: Session = Depends(get_db)):
    return _export_report("pdf", payload, db)


@router.post("/export/csv")
def export_csv(payload: ReportExportRequest, db: Session = Depends(get_db)):
    return _export_report("csv", payload, db)


@router.post("/export/excel")
def export_excel(payload: ReportExportRequest, db: Session = Depends(get_db)):
    return _export_report("excel", payload, db)


@router.get("/history", response_model=list[ReportRecordOut])
def list_report_history(business_id: int = Query(...), db: Session = Depends(get_db)):
    return (
        db.query(ReportRecord)
        .filter(ReportRecord.business_id == business_id)
        .order_by(ReportRecord.created_at.desc())
        .limit(50)
        .all()
    )


@router.get("/{report_id}/download")
def download_report(report_id: int, db: Session = Depends(get_db)):
    rec = db.query(ReportRecord).filter(ReportRecord.id == report_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Report record not found.")
    fp = resolve_safe_path(settings.reports_dir, rec.file_path)
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Report file no longer exists on disk.")
    media_map = {
        "PDF": "application/pdf",
        "CSV": "text/csv",
        "EXCEL": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    return FileResponse(
        path=str(fp),
        media_type=media_map.get(rec.report_type, "application/octet-stream"),
        filename=sanitize_filename(rec.filename, "report"),
    )
