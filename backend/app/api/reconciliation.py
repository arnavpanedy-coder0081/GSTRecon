"""Reconciliation engine execution, review, manual linking, and multi-invoice allocation endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.money import ZERO, to_decimal
from app.database.session import get_db
from app.models.entities import (
    Business,
    Discrepancy,
    Invoice,
    ReconciliationJob,
    ReconciliationMatch,
    Transaction,
)
from app.reconciliation.engine import (
    get_allocated_by_invoice,
    get_allocated_by_transaction,
    get_or_create_rules,
    refresh_reconciliation_statuses,
)
from app.schemas.dto import (
    DiscrepancyOut,
    JobOut,
    ManualMatchRequest,
    MatchDecisionRequest,
    MatchingRuleOut,
    MatchingRuleUpdate,
    MatchOut,
    MultiInvoiceAllocationRequest,
    ReconciliationStartRequest,
)
from app.services.audit_service import log_audit
from app.workers.job_queue import job_manager

router = APIRouter(prefix="/reconciliation", tags=["Reconciliation"])


def _serialize_match(m: ReconciliationMatch, inv_map: dict[int, Invoice], txn_map: dict[int, Transaction]) -> MatchOut:
    inv = inv_map.get(m.invoice_id) if m.invoice_id else None
    txn = txn_map.get(m.transaction_id) if m.transaction_id else None
    evidence = {}
    if m.evidence_json:
        try:
            evidence = json.loads(m.evidence_json)
        except json.JSONDecodeError:
            evidence = {}
    return MatchOut(
        id=m.id,
        business_id=m.business_id,
        invoice_id=m.invoice_id,
        transaction_id=m.transaction_id,
        matched_amount=to_decimal(m.matched_amount),
        confidence_score=m.confidence_score,
        matching_method=m.matching_method,
        match_status=m.match_status,
        review_status=m.review_status,
        evidence=evidence,
        notes=m.notes,
        invoice_number=inv.invoice_number if inv else None,
        invoice_date=inv.invoice_date if inv else None,
        invoice_total=to_decimal(inv.total_amount) if inv else None,
        buyer_name=inv.buyer_name if inv else None,
        seller_name=inv.seller_name if inv else None,
        transaction_date=txn.transaction_date if txn else None,
        transaction_description=txn.description if txn else None,
        transaction_reference=txn.reference_number if txn else None,
        transaction_credit=to_decimal(txn.credit_amount) if txn else None,
        created_at=m.created_at,
        updated_at=m.updated_at,
    )


def _serialize_job(job: ReconciliationJob) -> JobOut:
    result = None
    if job.result_json:
        try:
            result = json.loads(job.result_json)
        except json.JSONDecodeError:
            result = None
    return JobOut(
        id=job.id,
        business_id=job.business_id,
        job_type=job.job_type,
        job_status=job.job_status,
        progress=job.progress,
        total_items=job.total_items,
        processed_items=job.processed_items,
        result=result,
        error_message=job.error_message,
        cancel_requested=job.cancel_requested,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


@router.post("/start", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def start_reconciliation(payload: ReconciliationStartRequest, db: Session = Depends(get_db)):
    biz = db.query(Business).filter(Business.id == payload.business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found.")

    inv_count = db.query(Invoice).filter(Invoice.business_id == payload.business_id).count()
    job = job_manager.enqueue(
        db,
        job_type="RECONCILIATION",
        business_id=payload.business_id,
        payload={
            "business_id": payload.business_id,
            "clear_unreviewed": payload.clear_unreviewed,
        },
        total_items=inv_count,
    )
    return _serialize_job(job)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_reconciliation_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(ReconciliationJob).filter(ReconciliationJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return _serialize_job(job)


@router.get("/results", response_model=list[MatchOut])
def get_reconciliation_results(
    business_id: int = Query(...),
    match_status: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(ReconciliationMatch).filter(ReconciliationMatch.business_id == business_id)
    if match_status and match_status != "ALL":
        q = q.filter(ReconciliationMatch.match_status == match_status)
    if review_status and review_status != "ALL":
        q = q.filter(ReconciliationMatch.review_status == review_status)
    matches = q.order_by(ReconciliationMatch.confidence_score.desc(), ReconciliationMatch.id.desc()).all()

    inv_map = {i.id: i for i in db.query(Invoice).filter(Invoice.business_id == business_id).all()}
    txn_map = {t.id: t for t in db.query(Transaction).filter(Transaction.business_id == business_id).all()}
    return [_serialize_match(m, inv_map, txn_map) for m in matches]


@router.get("/discrepancies", response_model=list[DiscrepancyOut])
def get_reconciliation_discrepancies(
    business_id: int = Query(...),
    discrepancy_type: Optional[str] = Query(default=None),
    resolution_status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(Discrepancy).filter(Discrepancy.business_id == business_id)
    if discrepancy_type and discrepancy_type != "ALL":
        q = q.filter(Discrepancy.discrepancy_type == discrepancy_type)
    if resolution_status and resolution_status != "ALL":
        q = q.filter(Discrepancy.resolution_status == resolution_status)
    rows = q.order_by(Discrepancy.created_at.desc(), Discrepancy.id.desc()).all()
    inv_map = {i.id: i for i in db.query(Invoice).filter(Invoice.business_id == business_id).all()}
    txn_map = {t.id: t for t in db.query(Transaction).filter(Transaction.business_id == business_id).all()}

    out = []
    for d in rows:
        inv = inv_map.get(d.invoice_id) if d.invoice_id else None
        txn = txn_map.get(d.transaction_id) if d.transaction_id else None
        ev = {}
        if d.evidence_json:
            try:
                ev = json.loads(d.evidence_json)
            except json.JSONDecodeError:
                ev = {}
        out.append(
            DiscrepancyOut(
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
        )
    return out


@router.post("/matches/{match_id}/approve", response_model=MatchOut)
def approve_match(match_id: int, payload: MatchDecisionRequest | None = None, db: Session = Depends(get_db)):
    m = db.query(ReconciliationMatch).filter(ReconciliationMatch.id == match_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Match not found.")

    # Guard against double allocation of transaction credit
    if m.transaction_id is not None and m.review_status != "APPROVED":
        txn = db.query(Transaction).filter(Transaction.id == m.transaction_id).first()
        if txn:
            already = get_allocated_by_transaction(db, m.business_id, approved_only=True).get(txn.id, ZERO)
            available = max(ZERO, to_decimal(txn.credit_amount) - already)
            if to_decimal(m.matched_amount) > available + Decimal("0.01"):
                raise HTTPException(
                    status_code=409,
                    detail=f"Cannot approve: would over-allocate transaction credit (available ₹{available:.2f}).",
                )

    m.review_status = "APPROVED"
    if payload and payload.notes:
        m.notes = payload.notes

    # Mark matching open discrepancy resolved if applicable
    if m.invoice_id and m.transaction_id:
        for d in (
            db.query(Discrepancy)
            .filter(
                Discrepancy.business_id == m.business_id,
                Discrepancy.resolution_status == "OPEN",
                ((Discrepancy.invoice_id == m.invoice_id) & (Discrepancy.transaction_id == m.transaction_id)),
            )
            .all()
        ):
            d.resolution_status = "RESOLVED"
            d.resolved_at = datetime.now(timezone.utc)
            d.resolution_notes = (payload.notes if payload and payload.notes else "Match approved by user.")

    db.flush()
    refresh_reconciliation_statuses(db, m.business_id)
    log_audit(
        db,
        business_id=m.business_id,
        action="MATCH_APPROVED",
        entity_type="reconciliation_match",
        entity_id=m.id,
        details=f"Approved match #{m.id} amount={m.matched_amount:.2f}",
    )
    db.commit()
    db.refresh(m)

    inv_map = {m.invoice_id: db.query(Invoice).filter(Invoice.id == m.invoice_id).first()} if m.invoice_id else {}
    txn_map = {m.transaction_id: db.query(Transaction).filter(Transaction.id == m.transaction_id).first()} if m.transaction_id else {}
    return _serialize_match(m, {k: v for k, v in inv_map.items() if v}, {k: v for k, v in txn_map.items() if v})


@router.post("/matches/{match_id}/reject", response_model=MatchOut)
def reject_match(match_id: int, payload: MatchDecisionRequest | None = None, db: Session = Depends(get_db)):
    m = db.query(ReconciliationMatch).filter(ReconciliationMatch.id == match_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Match not found.")
    m.review_status = "REJECTED"
    if payload and payload.notes:
        m.notes = payload.notes
    db.flush()
    refresh_reconciliation_statuses(db, m.business_id)
    log_audit(
        db,
        business_id=m.business_id,
        action="MATCH_REJECTED",
        entity_type="reconciliation_match",
        entity_id=m.id,
        details=f"Rejected match #{m.id}",
    )
    db.commit()
    db.refresh(m)

    inv_map = {m.invoice_id: db.query(Invoice).filter(Invoice.id == m.invoice_id).first()} if m.invoice_id else {}
    txn_map = {m.transaction_id: db.query(Transaction).filter(Transaction.id == m.transaction_id).first()} if m.transaction_id else {}
    return _serialize_match(m, {k: v for k, v in inv_map.items() if v}, {k: v for k, v in txn_map.items() if v})


@router.post("/matches/manual", response_model=MatchOut, status_code=status.HTTP_201_CREATED)
def create_manual_match(payload: ManualMatchRequest, db: Session = Depends(get_db)):
    inv = db.query(Invoice).filter(Invoice.id == payload.invoice_id, Invoice.business_id == payload.business_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invoice not found for this business.")
    txn = db.query(Transaction).filter(Transaction.id == payload.transaction_id, Transaction.business_id == payload.business_id).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found for this business.")
    credit = to_decimal(txn.credit_amount)
    if credit <= ZERO:
        raise HTTPException(status_code=400, detail="Only bank credit transactions can be linked to sales invoices.")

    txn_alloc = get_allocated_by_transaction(db, payload.business_id, approved_only=True).get(txn.id, ZERO)
    txn_avail = max(ZERO, credit - txn_alloc)
    inv_alloc = get_allocated_by_invoice(db, payload.business_id, approved_only=True).get(inv.id, ZERO)
    inv_rem = max(ZERO, to_decimal(inv.total_amount) - inv_alloc)

    if payload.matched_amount is not None:
        alloc_amt = to_decimal(payload.matched_amount)
    else:
        alloc_amt = min(txn_avail, inv_rem) if inv_rem > ZERO else txn_avail

    if alloc_amt <= ZERO:
        raise HTTPException(status_code=400, detail="No available credit left on this transaction.")
    if alloc_amt > txn_avail + Decimal("0.01"):
        raise HTTPException(
            status_code=409,
            detail=f"Allocation ₹{alloc_amt:.2f} exceeds available transaction credit ₹{txn_avail:.2f}.",
        )

    if inv_rem > ZERO and alloc_amt < inv_rem - Decimal("0.01"):
        m_status = "PARTIAL_PAYMENT"
    elif inv_rem > ZERO and alloc_amt > inv_rem + Decimal("0.01"):
        m_status = "OVERPAYMENT"
    else:
        m_status = "MANUAL_MATCH"

    evidence = {
        "reasons": ["Manually linked and approved by user."],
        "warnings": [],
        "amount_relation": m_status,
        "transaction_available_before": f"{txn_avail:.2f}",
        "invoice_remaining_before": f"{inv_rem:.2f}",
    }
    m = ReconciliationMatch(
        business_id=payload.business_id,
        invoice_id=inv.id,
        transaction_id=txn.id,
        matched_amount=alloc_amt,
        confidence_score=100.0,
        matching_method="MANUAL",
        match_status=m_status,
        review_status="APPROVED",
        evidence_json=json.dumps(evidence),
        notes=payload.notes,
    )
    db.add(m)
    db.flush()

    # Resolve related open unmatched discrepancies for this invoice if fully paid
    if inv_rem - alloc_amt <= Decimal("0.01"):
        for d in db.query(Discrepancy).filter(
            Discrepancy.business_id == payload.business_id,
            Discrepancy.invoice_id == inv.id,
            Discrepancy.discrepancy_type.in_(["UNMATCHED_INVOICE", "PARTIAL_PAYMENT", "REQUIRES_MANUAL_REVIEW"]),
            Discrepancy.resolution_status == "OPEN",
        ).all():
            d.resolution_status = "RESOLVED"
            d.resolved_at = datetime.now(timezone.utc)
            d.resolution_notes = payload.notes or "Resolved via manual match."

    refresh_reconciliation_statuses(db, payload.business_id)
    log_audit(
        db,
        business_id=payload.business_id,
        action="MANUAL_MATCH_CREATED",
        entity_type="reconciliation_match",
        entity_id=m.id,
        details=f"Linked invoice #{inv.id} with txn #{txn.id} amount={alloc_amt:.2f}",
    )
    db.commit()
    db.refresh(m)
    return _serialize_match(m, {inv.id: inv}, {txn.id: txn})


@router.post("/allocations/multi-invoice", response_model=list[MatchOut], status_code=status.HTTP_201_CREATED)
def allocate_multi_invoice(payload: MultiInvoiceAllocationRequest, db: Session = Depends(get_db)):
    txn = db.query(Transaction).filter(Transaction.id == payload.transaction_id, Transaction.business_id == payload.business_id).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found for this business.")
    credit = to_decimal(txn.credit_amount)
    if credit <= ZERO:
        raise HTTPException(status_code=400, detail="Only credit transactions can be allocated.")

    txn_alloc = get_allocated_by_transaction(db, payload.business_id, approved_only=True).get(txn.id, ZERO)
    available = max(ZERO, credit - txn_alloc)
    requested_total = sum((to_decimal(a.amount) for a in payload.allocations), ZERO)

    if requested_total > available + Decimal("0.01"):
        raise HTTPException(
            status_code=409,
            detail=f"Total allocation ₹{requested_total:.2f} exceeds available transaction credit ₹{available:.2f}.",
        )

    inv_ids = [a.invoice_id for a in payload.allocations]
    invoices = db.query(Invoice).filter(Invoice.business_id == payload.business_id, Invoice.id.in_(inv_ids)).all()
    inv_map = {i.id: i for i in invoices}
    if len(inv_map) != len(set(inv_ids)):
        raise HTTPException(status_code=404, detail="One or more invoices not found for this business.")

    inv_alloc_map = get_allocated_by_invoice(db, payload.business_id, approved_only=True)
    created: list[ReconciliationMatch] = []

    for item in payload.allocations:
        inv = inv_map[item.invoice_id]
        amt = to_decimal(item.amount)
        rem = max(ZERO, to_decimal(inv.total_amount) - inv_alloc_map.get(inv.id, ZERO))
        status_label = "PARTIAL_PAYMENT" if rem > ZERO and amt < rem - Decimal("0.01") else "MANUAL_MATCH"
        m = ReconciliationMatch(
            business_id=payload.business_id,
            invoice_id=inv.id,
            transaction_id=txn.id,
            matched_amount=amt,
            confidence_score=100.0,
            matching_method="MANUAL_MULTI_ALLOC",
            match_status=status_label,
            review_status="APPROVED",
            evidence_json=json.dumps({
                "reasons": [f"Allocated ₹{amt:.2f} from multi-invoice payment txn #{txn.id}."],
                "warnings": [],
                "multi_invoice_total": f"{requested_total:.2f}",
            }),
            notes=payload.notes,
        )
        db.add(m)
        created.append(m)

    db.flush()
    refresh_reconciliation_statuses(db, payload.business_id)
    log_audit(
        db,
        business_id=payload.business_id,
        action="MULTI_INVOICE_ALLOCATION",
        entity_type="transaction",
        entity_id=txn.id,
        details=f"Allocated ₹{requested_total:.2f} across {len(created)} invoice(s).",
    )
    db.commit()
    for m in created:
        db.refresh(m)
    return [_serialize_match(m, inv_map, {txn.id: txn}) for m in created]


@router.get("/rules/{business_id}", response_model=MatchingRuleOut)
def get_rules(business_id: int, db: Session = Depends(get_db)):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found.")
    rule = get_or_create_rules(db, business_id)
    db.commit()
    return rule


@router.put("/rules/{business_id}", response_model=MatchingRuleOut)
def update_rules(business_id: int, payload: MatchingRuleUpdate, db: Session = Depends(get_db)):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found.")
    rule = get_or_create_rules(db, business_id)
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        if k == "amount_tolerance" and v is not None:
            setattr(rule, k, to_decimal(v))
        else:
            setattr(rule, k, v)
    log_audit(
        db,
        business_id=business_id,
        action="RULES_UPDATED",
        entity_type="matching_rule",
        entity_id=rule.id,
        details=f"Updated matching rules: {', '.join(sorted(updates.keys()))}",
    )
    db.commit()
    db.refresh(rule)
    return rule
