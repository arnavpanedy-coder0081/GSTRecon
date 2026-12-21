"""Persistent SQLite-backed background worker queue."""

from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from app.database.session import session_scope
from app.models.entities import AppSetting, Invoice, ReconciliationJob
from app.extraction.pdf_extractor import extract_invoice_from_pdf
from app.reconciliation.engine import run_reconciliation
from app.services.audit_service import log_audit

logger = logging.getLogger("gstrecon.workers")

JobHandler = Callable[[int, dict[str, Any], Callable[[int, int, str], None], Callable[[], bool]], dict[str, Any]]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BackgroundJobManager:
    """Thread-pooled local job runner persisting state in SQLite."""

    def __init__(self, max_workers: int = 2) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="gstrecon-worker")
        self._cancel_events: dict[int, threading.Event] = {}
        self._lock = threading.Lock()
        self._handlers: dict[str, JobHandler] = {}
        self.register_default_handlers()

    def register_handler(self, job_type: str, handler: JobHandler) -> None:
        self._handlers[job_type] = handler

    def register_default_handlers(self) -> None:
        self.register_handler("INVOICE_EXTRACTION", self._handle_invoice_extraction)
        self.register_handler("RECONCILIATION", self._handle_reconciliation)

    def recover_interrupted_jobs(self) -> int:
        """Mark jobs left in RUNNING or QUEUED after an unclean shutdown as FAILED (retryable)."""
        with session_scope() as db:
            stale = (
                db.query(ReconciliationJob)
                .filter(ReconciliationJob.job_status.in_(["RUNNING", "QUEUED"]))
                .all()
            )
            for job in stale:
                job.job_status = "FAILED"
                job.error_message = "Job was interrupted by an application restart. You may retry it."
                job.completed_at = _utcnow()
            count = len(stale)
        if count:
            logger.warning("Recovered %d interrupted background job(s).", count)
        return count

    def enqueue(
        self,
        db: Session,
        *,
        job_type: str,
        business_id: Optional[int],
        payload: dict[str, Any],
        total_items: int = 0,
    ) -> ReconciliationJob:
        if job_type not in self._handlers:
            raise ValueError(f"Unsupported job type: {job_type}")

        job = ReconciliationJob(
            business_id=business_id,
            job_type=job_type,
            job_status="QUEUED",
            progress=0,
            total_items=total_items,
            processed_items=0,
            payload_json=json.dumps(payload),
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        cancel_event = threading.Event()
        with self._lock:
            self._cancel_events[job.id] = cancel_event

        self._executor.submit(self._run_job, job.id, job_type, payload, cancel_event)
        return job

    def request_cancel(self, db: Session, job_id: int) -> Optional[ReconciliationJob]:
        job = db.query(ReconciliationJob).filter(ReconciliationJob.id == job_id).first()
        if not job:
            return None
        if job.job_status in ("COMPLETED", "FAILED", "CANCELLED"):
            return job
        job.cancel_requested = True
        if job.job_status == "QUEUED":
            job.job_status = "CANCELLED"
            job.completed_at = _utcnow()
        db.commit()
        db.refresh(job)

        with self._lock:
            ev = self._cancel_events.get(job_id)
            if ev:
                ev.set()
        return job

    def retry_job(self, db: Session, job_id: int) -> Optional[ReconciliationJob]:
        old = db.query(ReconciliationJob).filter(ReconciliationJob.id == job_id).first()
        if not old:
            return None
        if old.job_status not in ("FAILED", "CANCELLED"):
            raise ValueError("Only failed or cancelled jobs can be retried.")
        payload = json.loads(old.payload_json or "{}")
        return self.enqueue(
            db,
            job_type=old.job_type,
            business_id=old.business_id,
            payload=payload,
            total_items=old.total_items,
        )

    def _run_job(self, job_id: int, job_type: str, payload: dict[str, Any], cancel_event: threading.Event) -> None:
        def update_progress(processed: int, total: int, _msg: str = "") -> None:
            pct = int((processed / total) * 100) if total > 0 else 0
            pct = max(0, min(99, pct))
            with session_scope() as db:
                j = db.query(ReconciliationJob).filter(ReconciliationJob.id == job_id).first()
                if j and j.job_status == "RUNNING":
                    j.processed_items = processed
                    j.total_items = total
                    j.progress = pct

        def is_cancelled() -> bool:
            return cancel_event.is_set()

        try:
            with session_scope() as db:
                j = db.query(ReconciliationJob).filter(ReconciliationJob.id == job_id).first()
                if not j or j.cancel_requested or j.job_status == "CANCELLED":
                    return
                j.job_status = "RUNNING"
                j.started_at = _utcnow()

            handler = self._handlers[job_type]
            result = handler(job_id, payload, update_progress, is_cancelled)

            with session_scope() as db:
                j = db.query(ReconciliationJob).filter(ReconciliationJob.id == job_id).first()
                if j:
                    if is_cancelled() or result.get("status") == "CANCELLED":
                        j.job_status = "CANCELLED"
                    else:
                        j.job_status = "COMPLETED"
                        j.progress = 100
                        j.processed_items = j.total_items
                    j.result_json = json.dumps(result)
                    j.completed_at = _utcnow()
        except Exception as exc:
            logger.exception("Background job %s (%s) failed", job_id, job_type)
            with session_scope() as db:
                j = db.query(ReconciliationJob).filter(ReconciliationJob.id == job_id).first()
                if j:
                    j.job_status = "FAILED"
                    j.error_message = str(exc)[:1000]
                    j.completed_at = _utcnow()
        finally:
            with self._lock:
                self._cancel_events.pop(job_id, None)

    def _handle_invoice_extraction(
        self,
        _job_id: int,
        payload: dict[str, Any],
        progress_cb: Callable[[int, int, str], None],
        cancel_check: Callable[[], bool],
    ) -> dict[str, Any]:
        invoice_ids: list[int] = payload.get("invoice_ids", [])
        business_id: Optional[int] = payload.get("business_id")
        total = len(invoice_ids)
        extracted = 0
        needs_review = 0
        failed = 0

        with session_scope() as db:
            ocr_setting = db.query(AppSetting).filter(AppSetting.key == "auto_run_ocr").first()
            run_ocr = (ocr_setting.value.lower() == "true") if ocr_setting else True

        for idx, inv_id in enumerate(invoice_ids):
            if cancel_check():
                return {"status": "CANCELLED", "extracted": extracted, "needs_review": needs_review, "failed": failed}
            progress_cb(idx, max(1, total), f"Processing invoice {inv_id}")

            with session_scope() as db:
                inv = db.query(Invoice).filter(Invoice.id == inv_id).first()
                if not inv:
                    continue
                inv.extraction_status = "PROCESSING"
                db.commit()

                pdf_path = Path(inv.file_path)
                data = extract_invoice_from_pdf(pdf_path, run_ocr=run_ocr)

                inv.invoice_number = data.invoice_number
                inv.invoice_date = data.invoice_date
                inv.due_date = data.due_date
                inv.seller_name = data.seller_name
                inv.buyer_name = data.buyer_name
                inv.seller_gstin = data.seller_gstin
                inv.buyer_gstin = data.buyer_gstin
                inv.taxable_amount = data.taxable_amount
                inv.cgst_amount = data.cgst_amount
                inv.sgst_amount = data.sgst_amount
                inv.igst_amount = data.igst_amount
                inv.total_amount = data.total_amount
                inv.extraction_status = data.extraction_status
                inv.extraction_method = data.extraction_method
                inv.extraction_confidence = data.extraction_confidence
                inv.extraction_notes = "\n".join(data.extraction_notes) if data.extraction_notes else None
                inv.raw_text = data.raw_text

                # Detect duplicate invoice number within the same business
                if inv.invoice_number:
                    dup = (
                        db.query(Invoice)
                        .filter(
                            Invoice.business_id == inv.business_id,
                            Invoice.id != inv.id,
                            Invoice.invoice_number == inv.invoice_number,
                        )
                        .first()
                    )
                    if dup:
                        inv.is_duplicate_number = True
                        dup.is_duplicate_number = True

                if data.extraction_status == "EXTRACTED":
                    extracted += 1
                elif data.extraction_status == "FAILED":
                    failed += 1
                else:
                    needs_review += 1

                log_audit(
                    db,
                    business_id=inv.business_id,
                    action="INVOICE_EXTRACTED",
                    entity_type="invoice",
                    entity_id=inv.id,
                    details=f"status={data.extraction_status} method={data.extraction_method} conf={data.extraction_confidence}",
                )

            progress_cb(idx + 1, max(1, total), f"Finished invoice {inv_id}")

        return {
            "status": "COMPLETED",
            "business_id": business_id,
            "total": total,
            "extracted": extracted,
            "needs_review": needs_review,
            "failed": failed,
        }

    def _handle_reconciliation(
        self,
        _job_id: int,
        payload: dict[str, Any],
        progress_cb: Callable[[int, int, str], None],
        cancel_check: Callable[[], bool],
    ) -> dict[str, Any]:
        business_id = int(payload["business_id"])
        clear_unreviewed = bool(payload.get("clear_unreviewed", True))
        with session_scope() as db:
            return run_reconciliation(
                db,
                business_id=business_id,
                clear_unreviewed=clear_unreviewed,
                progress_cb=progress_cb,
                cancel_check=cancel_check,
            )

    def shutdown(self, wait: bool = False) -> None:
        with self._lock:
            for ev in self._cancel_events.values():
                ev.set()
        self._executor.shutdown(wait=wait)


job_manager = BackgroundJobManager(max_workers=2)
