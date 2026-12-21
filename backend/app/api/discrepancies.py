"""Dedicated discrepancy management endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.money import to_decimal
from app.database.session import get_db
from app.models.entities import Discrepancy, Invoice, Transaction
from app.schemas.dto import DiscrepancyOut, DiscrepancyUpdate
from app.services.audit_service import log_audit

router = APIRouter(prefix="/discrepancies", tags=["Discrepancies"])


def _serialize(d: Discrepancy, inv_map: dict[int, Invoice], txn_map: dict[int, Transaction]) -> DiscrepancyOut:
    inv = inv_map.get(d.invoice_id) if d.invoice_id else None
    txn = txn_map.get(d.transaction_id) if d.transaction_id else None
    ev = {}
    if d.evidence_json:
        try:
            ev = json.loads(d.evidence_json)
        except json.JSONDecodeError:
            ev = {}
    return DiscrepancyOut(
        id=d.id,
        business_id=d.business_id,
        invoice_id=d.invoice_id,
        transaction_id=d.transaction_id,
        discrepancy_type=d.discrepancy_type,
        expected_amount=to_decimal(d.expected_amount),
        actual_amount=to_decimal(d.actual_amount),
        difference_amount=to_decimal(d.difference_amount),
        description=d.description,
        evidence=ev,
        resolution_status=d.resolution_status,
        resolution_notes=d.resolution_notes,
        invoice_number=inv.invoice_number if inv else None,
        transaction_reference=txn.reference_number if txn else None,
        transaction_description=txn.description if txn else None,
        created_at=d.created_at,
        resolved_at=d.resolved_at,
    )


@router.get("", response_model=list[DiscrepancyOut])
def list_discrepancies(
    business_id: int = Query(...),
    discrepancy_type: Optional[str] = Query(default=None),
    resolution_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Discrepancy).filter(Discrepancy.business_id == business_id)
    if discrepancy_type and discrepancy_type != "ALL":
        q = q.filter(Discrepancy.discrepancy_type == discrepancy_type)
    if resolution_status and resolution_status != "ALL":
        q = q.filter(Discrepancy.resolution_status == resolution_status)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(Discrepancy.description.ilike(like), Discrepancy.resolution_notes.ilike(like)))
    rows = q.order_by(Discrepancy.created_at.desc(), Discrepancy.id.desc()).all()
    inv_map = {i.id: i for i in db.query(Invoice).filter(Invoice.business_id == business_id).all()}
    txn_map = {t.id: t for t in db.query(Transaction).filter(Transaction.business_id == business_id).all()}
    return [_serialize(d, inv_map, txn_map) for d in rows]


@router.put("/{discrepancy_id}", response_model=DiscrepancyOut)
def update_discrepancy(discrepancy_id: int, payload: DiscrepancyUpdate, db: Session = Depends(get_db)):
    d = db.query(Discrepancy).filter(Discrepancy.id == discrepancy_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Discrepancy not found.")
    if payload.resolution_status is not None:
        d.resolution_status = payload.resolution_status
        if payload.resolution_status in ("RESOLVED", "DISMISSED"):
            d.resolved_at = datetime.now(timezone.utc)
        else:
            d.resolved_at = None
    if payload.resolution_notes is not None:
        d.resolution_notes = payload.resolution_notes

    log_audit(
        db,
        business_id=d.business_id,
        action="DISCREPANCY_UPDATED",
        entity_type="discrepancy",
        entity_id=d.id,
        details=f"status={d.resolution_status}",
    )
    db.commit()
    db.refresh(d)
    inv_map = {d.invoice_id: db.query(Invoice).filter(Invoice.id == d.invoice_id).first()} if d.invoice_id else {}
    txn_map = {d.transaction_id: db.query(Transaction).filter(Transaction.id == d.transaction_id).first()} if d.transaction_id else {}
    return _serialize(d, {k: v for k, v in inv_map.items() if v}, {k: v for k, v in txn_map.items() if v})
