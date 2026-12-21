"""Background job monitoring, cancellation, and retry endpoints."""

from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import ReconciliationJob
from app.schemas.dto import JobOut
from app.workers.job_queue import job_manager

router = APIRouter(prefix="/jobs", tags=["Jobs"])


def _serialize(job: ReconciliationJob) -> JobOut:
    res = None
    if job.result_json:
        try:
            res = json.loads(job.result_json)
        except json.JSONDecodeError:
            res = None
    return JobOut(
        id=job.id,
        business_id=job.business_id,
        job_type=job.job_type,
        job_status=job.job_status,
        progress=job.progress,
        total_items=job.total_items,
        processed_items=job.processed_items,
        result=res,
        error_message=job.error_message,
        cancel_requested=job.cancel_requested,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


@router.get("", response_model=list[JobOut])
def list_jobs(
    business_id: Optional[int] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = db.query(ReconciliationJob)
    if business_id is not None:
        q = q.filter(ReconciliationJob.business_id == business_id)
    rows = q.order_by(ReconciliationJob.created_at.desc(), ReconciliationJob.id.desc()).limit(limit).all()
    return [_serialize(r) for r in rows]


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(ReconciliationJob).filter(ReconciliationJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return _serialize(job)


@router.post("/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: int, db: Session = Depends(get_db)):
    job = job_manager.request_cancel(db, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return _serialize(job)


@router.post("/{job_id}/retry", response_model=JobOut)
def retry_job(job_id: int, db: Session = Depends(get_db)):
    try:
        job = job_manager.retry_job(db, job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return _serialize(job)
