"""Invoice upload, extraction, preview, search, edit, and delete endpoints."""

from __future__ import annotations

import uuid
from decimal import Decimal
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.money import ZERO, to_decimal
from app.core.security import resolve_safe_path, sanitize_filename, sha256_bytes, validate_pdf_bytes
from app.database.session import get_db
from app.models.entities import Business, Invoice
from app.reconciliation.engine import get_allocated_by_invoice, refresh_reconciliation_statuses
from app.schemas.dto import (
    InvoiceOut,
    InvoiceUpdate,
    InvoiceUploadItemResult,
    InvoiceUploadResponse,
)
from app.services.audit_service import log_audit
from app.workers.job_queue import job_manager

router = APIRouter(prefix="/invoices", tags=["Invoices"])


def _serialize_invoice(inv: Invoice, allocated: Decimal) -> InvoiceOut:
    total = to_decimal(inv.total_amount)
    remaining = max(ZERO, total - allocated)
    return InvoiceOut(
        id=inv.id,
        business_id=inv.business_id,
        invoice_number=inv.invoice_number,
        invoice_date=inv.invoice_date,
        due_date=inv.due_date,
        seller_name=inv.seller_name,
        buyer_name=inv.buyer_name,
        seller_gstin=inv.seller_gstin,
        buyer_gstin=inv.buyer_gstin,
        category=inv.category,
        taxable_amount=to_decimal(inv.taxable_amount),
        cgst_amount=to_decimal(inv.cgst_amount),
        sgst_amount=to_decimal(inv.sgst_amount),
        igst_amount=to_decimal(inv.igst_amount),
        total_amount=total,
        extraction_status=inv.extraction_status,
        extraction_method=inv.extraction_method,
        extraction_confidence=inv.extraction_confidence,
        extraction_notes=inv.extraction_notes,
        original_filename=inv.original_filename,
        file_hash=inv.file_hash,
        is_duplicate_number=inv.is_duplicate_number,
        reconciliation_status=inv.reconciliation_status,
        manually_edited=inv.manually_edited,
        allocated_amount=allocated,
        remaining_amount=remaining,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
    )


@router.post("/upload", response_model=InvoiceUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_invoices(
    business_id: int = Form(...),
    category: str = Form("Sales"),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found.")

    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")
    if len(files) > settings.max_bulk_upload_files:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum {settings.max_bulk_upload_files} PDFs can be uploaded per batch.",
        )

    biz_dir = settings.invoices_dir / f"biz_{business_id}"
    biz_dir.mkdir(parents=True, exist_ok=True)

    results: list[InvoiceUploadItemResult] = []
    queued_ids: list[int] = []
    duplicates = 0
    errors = 0

    for up in files:
        safe_name = sanitize_filename(up.filename, default="invoice.pdf")
        if not safe_name.lower().endswith(".pdf"):
            safe_name += ".pdf"

        try:
            data = await up.read()
            validate_pdf_bytes(data, settings.max_pdf_size_bytes)
        except HTTPException as exc:
            errors += 1
            results.append(InvoiceUploadItemResult(filename=safe_name, status="ERROR", message=str(exc.detail)))
            continue

        file_hash = sha256_bytes(data)
        existing = (
            db.query(Invoice)
            .filter(Invoice.business_id == business_id, Invoice.file_hash == file_hash)
            .first()
        )
        if existing:
            duplicates += 1
            results.append(
                InvoiceUploadItemResult(
                    filename=safe_name,
                    status="DUPLICATE",
                    invoice_id=existing.id,
                    message="Identical PDF file was already uploaded for this business.",
                )
            )
            continue

        stored_name = f"{uuid.uuid4().hex}_{safe_name}"
        target_path = resolve_safe_path(biz_dir, stored_name)
        target_path.write_bytes(data)

        inv = Invoice(
            business_id=business_id,
            category=category or "Sales",
            original_filename=up.filename or safe_name,
            file_path=str(target_path),
            file_hash=file_hash,
            extraction_status="PENDING",
            reconciliation_status="UNMATCHED",
        )
        db.add(inv)
        db.flush()
        queued_ids.append(inv.id)
        results.append(
            InvoiceUploadItemResult(
                filename=safe_name,
                status="QUEUED",
                invoice_id=inv.id,
                message="Queued for PDF extraction.",
            )
        )

    db.commit()

    job_id = None
    if queued_ids:
        log_audit(
            db,
            business_id=business_id,
            action="INVOICES_UPLOADED",
            entity_type="invoice",
            details=f"Queued {len(queued_ids)} invoice(s) for extraction; {duplicates} duplicate(s); {errors} error(s).",
        )
        db.commit()
        job = job_manager.enqueue(
            db,
            job_type="INVOICE_EXTRACTION",
            business_id=business_id,
            payload={"business_id": business_id, "invoice_ids": queued_ids},
            total_items=len(queued_ids),
        )
        job_id = job.id

    return InvoiceUploadResponse(
        job_id=job_id,
        accepted=len(queued_ids),
        duplicates=duplicates,
        errors=errors,
        items=results,
    )


@router.get("", response_model=list[InvoiceOut])
def list_invoices(
    business_id: int = Query(...),
    search: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    extraction_status: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Invoice).filter(Invoice.business_id == business_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Invoice.invoice_number.ilike(like),
                Invoice.seller_name.ilike(like),
                Invoice.buyer_name.ilike(like),
                Invoice.seller_gstin.ilike(like),
                Invoice.buyer_gstin.ilike(like),
                Invoice.original_filename.ilike(like),
            )
        )
    if status_filter and status_filter != "ALL":
        q = q.filter(Invoice.reconciliation_status == status_filter)
    if extraction_status and extraction_status != "ALL":
        q = q.filter(Invoice.extraction_status == extraction_status)
    if category and category != "ALL":
        q = q.filter(Invoice.category == category)

    invoices = q.order_by(Invoice.created_at.desc()).all()
    alloc_map = get_allocated_by_invoice(db, business_id, approved_only=True)
    return [_serialize_invoice(inv, alloc_map.get(inv.id, ZERO)) for inv in invoices]


@router.get("/{invoice_id}", response_model=InvoiceOut)
def get_invoice(invoice_id: int, db: Session = Depends(get_db)):
    inv = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    alloc_map = get_allocated_by_invoice(db, inv.business_id, approved_only=True)
    return _serialize_invoice(inv, alloc_map.get(inv.id, ZERO))


@router.get("/{invoice_id}/file")
def preview_invoice_file(invoice_id: int, db: Session = Depends(get_db)):
    inv = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    fp = resolve_safe_path(settings.invoices_dir, inv.file_path)
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Invoice PDF file not found on disk.")
    return FileResponse(
        path=str(fp),
        media_type="application/pdf",
        filename=sanitize_filename(inv.original_filename, default="invoice.pdf"),
        headers={"Content-Disposition": f'inline; filename="{sanitize_filename(inv.original_filename, "invoice.pdf")}"'},
    )


@router.put("/{invoice_id}", response_model=InvoiceOut)
def update_invoice(invoice_id: int, payload: InvoiceUpdate, db: Session = Depends(get_db)):
    inv = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        if k in ("taxable_amount", "cgst_amount", "sgst_amount", "igst_amount", "total_amount") and v is not None:
            setattr(inv, k, to_decimal(v))
        else:
            setattr(inv, k, v)
    inv.manually_edited = True
    if inv.extraction_status in ("NEEDS_MANUAL_REVIEW", "FAILED") and "extraction_status" not in updates:
        if inv.invoice_number and inv.invoice_date and to_decimal(inv.total_amount) > ZERO:
            inv.extraction_status = "VERIFIED"

    refresh_reconciliation_statuses(db, inv.business_id)
    log_audit(
        db,
        business_id=inv.business_id,
        action="INVOICE_UPDATED",
        entity_type="invoice",
        entity_id=inv.id,
        details=f"Manual edit fields: {', '.join(sorted(updates.keys()))}",
    )
    db.commit()
    db.refresh(inv)
    alloc_map = get_allocated_by_invoice(db, inv.business_id, approved_only=True)
    return _serialize_invoice(inv, alloc_map.get(inv.id, ZERO))


@router.post("/{invoice_id}/reprocess")
def reprocess_invoice(invoice_id: int, db: Session = Depends(get_db)):
    inv = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    inv.extraction_status = "PENDING"
    db.commit()
    job = job_manager.enqueue(
        db,
        job_type="INVOICE_EXTRACTION",
        business_id=inv.business_id,
        payload={"business_id": inv.business_id, "invoice_ids": [inv.id]},
        total_items=1,
    )
    return {"job_id": job.id, "status": "QUEUED"}


@router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice(invoice_id: int, db: Session = Depends(get_db)):
    inv = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    biz_id = inv.business_id
    fp_str = inv.file_path
    inv_num = inv.invoice_number or inv.original_filename
    db.delete(inv)
    db.flush()
    refresh_reconciliation_statuses(db, biz_id)
    log_audit(
        db,
        business_id=biz_id,
        action="INVOICE_DELETED",
        entity_type="invoice",
        entity_id=invoice_id,
        details=f"Deleted invoice '{inv_num}'",
    )
    db.commit()
    # Clean up physical PDF safely
    try:
        fp = resolve_safe_path(settings.invoices_dir, fp_str)
        if fp.exists():
            fp.unlink()
    except Exception:
        pass
    return None
