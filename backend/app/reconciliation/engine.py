"""Persistent Reconciliation Engine managing allocations, matches, and discrepancies."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from decimal import Decimal
from typing import Callable, Optional

from sqlalchemy.orm import Session

from app.core.money import ZERO, to_decimal
from app.models.entities import (
    Business,
    Discrepancy,
    Invoice,
    MatchingRule,
    ReconciliationMatch,
    Transaction,
)
from app.reconciliation.normalizer import normalize_invoice_number
from app.reconciliation.scorer import CandidateScore, score_invoice_transaction
from app.services.audit_service import log_audit

logger = logging.getLogger("gstrecon.reconciliation")


def get_or_create_rules(db: Session, business_id: int) -> MatchingRule:
    rule = db.query(MatchingRule).filter(MatchingRule.business_id == business_id).first()
    if rule is None:
        rule = MatchingRule(business_id=business_id)
        db.add(rule)
        db.flush()
    return rule


def get_allocated_by_invoice(db: Session, business_id: int, approved_only: bool = True) -> dict[int, Decimal]:
    q = db.query(ReconciliationMatch).filter(
        ReconciliationMatch.business_id == business_id,
        ReconciliationMatch.invoice_id.isnot(None),
    )
    if approved_only:
        q = q.filter(ReconciliationMatch.review_status == "APPROVED")
    else:
        q = q.filter(ReconciliationMatch.review_status != "REJECTED")
    totals: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for m in q.all():
        totals[m.invoice_id] += to_decimal(m.matched_amount)
    return dict(totals)


def get_allocated_by_transaction(db: Session, business_id: int, approved_only: bool = True) -> dict[int, Decimal]:
    q = db.query(ReconciliationMatch).filter(
        ReconciliationMatch.business_id == business_id,
        ReconciliationMatch.transaction_id.isnot(None),
    )
    if approved_only:
        q = q.filter(ReconciliationMatch.review_status == "APPROVED")
    else:
        q = q.filter(ReconciliationMatch.review_status != "REJECTED")
    totals: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for m in q.all():
        totals[m.transaction_id] += to_decimal(m.matched_amount)
    return dict(totals)


def refresh_reconciliation_statuses(db: Session, business_id: int) -> None:
    """Recompute invoice and transaction reconciliation statuses from persisted matches."""
    invoices = db.query(Invoice).filter(Invoice.business_id == business_id).all()
    txns = db.query(Transaction).filter(Transaction.business_id == business_id).all()
    matches = db.query(ReconciliationMatch).filter(ReconciliationMatch.business_id == business_id).all()

    inv_approved: dict[int, Decimal] = defaultdict(lambda: ZERO)
    inv_pending: list[ReconciliationMatch] = []
    inv_pending_by_id: dict[int, list[ReconciliationMatch]] = defaultdict(list)

    txn_approved: dict[int, Decimal] = defaultdict(lambda: ZERO)
    txn_pending_by_id: dict[int, list[ReconciliationMatch]] = defaultdict(list)

    for m in matches:
        if m.review_status == "APPROVED":
            if m.invoice_id is not None:
                inv_approved[m.invoice_id] += to_decimal(m.matched_amount)
            if m.transaction_id is not None:
                txn_approved[m.transaction_id] += to_decimal(m.matched_amount)
        elif m.review_status == "PENDING":
            inv_pending.append(m)
            if m.invoice_id is not None:
                inv_pending_by_id[m.invoice_id].append(m)
            if m.transaction_id is not None:
                txn_pending_by_id[m.transaction_id].append(m)

    for inv in invoices:
        total = to_decimal(inv.total_amount)
        paid = inv_approved.get(inv.id, ZERO)
        if total > ZERO and paid > total + Decimal("0.01"):
            inv.reconciliation_status = "OVERPAID"
        elif total > ZERO and paid >= total - Decimal("0.01"):
            inv.reconciliation_status = "MATCHED"
        elif paid > ZERO:
            inv.reconciliation_status = "PARTIAL_PAYMENT"
        elif inv_pending_by_id.get(inv.id):
            top = max(inv_pending_by_id[inv.id], key=lambda x: x.confidence_score)
            if top.match_status == "PARTIAL_PAYMENT":
                inv.reconciliation_status = "PARTIAL_CANDIDATE"
            elif top.match_status == "OVERPAYMENT":
                inv.reconciliation_status = "OVERPAYMENT_CANDIDATE"
            elif top.match_status == "DUPLICATE_PAYMENT":
                inv.reconciliation_status = "DUPLICATE_ALERT"
            else:
                inv.reconciliation_status = "PENDING_REVIEW"
        else:
            inv.reconciliation_status = "UNMATCHED"

    for txn in txns:
        credit = to_decimal(txn.credit_amount)
        if credit <= ZERO:
            txn.reconciliation_status = "DEBIT"
            continue
        alloc = txn_approved.get(txn.id, ZERO)
        if txn.is_duplicate:
            txn.reconciliation_status = "DUPLICATE"
        elif alloc >= credit - Decimal("0.01"):
            txn.reconciliation_status = "MATCHED"
        elif alloc > ZERO:
            txn.reconciliation_status = "PARTIALLY_ALLOCATED"
        elif txn_pending_by_id.get(txn.id):
            top = max(txn_pending_by_id[txn.id], key=lambda x: x.confidence_score)
            if top.match_status == "DUPLICATE_PAYMENT":
                txn.reconciliation_status = "DUPLICATE_ALERT"
            else:
                txn.reconciliation_status = "PENDING_REVIEW"
        else:
            txn.reconciliation_status = "UNMAPPED"


def run_reconciliation(
    db: Session,
    business_id: int,
    clear_unreviewed: bool = True,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> dict[str, int | str]:
    """Execute full hybrid reconciliation pipeline for a single business."""
    business = db.query(Business).filter(Business.id == business_id).first()
    if business is None:
        raise ValueError(f"Business {business_id} not found.")

    # Sort ALL candidates descending by confidence so strong partial matches citing an invoice number
    # are NEVER hijacked by coincidental amount-only matches on an unrelated invoice.
    # Also run deletes in an earlier step AFTER read-only scoring to prevent SQLite self-lock on progress_cb!
    rules = get_or_create_rules(db, business_id)

    invoices = db.query(Invoice).filter(Invoice.business_id == business_id).order_by(Invoice.invoice_date.asc()).all()
    credit_txns = (
        db.query(Transaction)
        .filter(Transaction.business_id == business_id, Transaction.credit_amount > 0)
        .order_by(Transaction.transaction_date.asc())
        .all()
    )

    rejected_pairs = {
        (m.invoice_id, m.transaction_id)
        for m in db.query(ReconciliationMatch)
        .filter(
            ReconciliationMatch.business_id == business_id,
            ReconciliationMatch.review_status == "REJECTED",
        )
        .all()
    }
    approved_pairs = {
        (m.invoice_id, m.transaction_id)
        for m in db.query(ReconciliationMatch)
        .filter(
            ReconciliationMatch.business_id == business_id,
            ReconciliationMatch.review_status == "APPROVED",
        )
        .all()
    }

    inv_allocated = get_allocated_by_invoice(db, business_id, approved_only=True)
    txn_allocated = get_allocated_by_transaction(db, business_id, approved_only=True)

    # Track remaining balances strictly in Decimal
    inv_remaining: dict[int, Decimal] = {
        inv.id: max(ZERO, to_decimal(inv.total_amount) - inv_allocated.get(inv.id, ZERO))
        for inv in invoices
    }
    txn_remaining: dict[int, Decimal] = {
        t.id: max(ZERO, to_decimal(t.credit_amount) - txn_allocated.get(t.id, ZERO))
        for t in credit_txns
    }

    # Pre-score phase (strictly read-only so progress callbacks never hit SQLite writer lock)
    candidates: list[CandidateScore] = []
    settled_dup_candidates: list[tuple[Invoice, Transaction, CandidateScore]] = []
    total_steps = max(1, len(invoices))
    for idx, inv in enumerate(invoices):
        if cancel_check and cancel_check():
            return {"status": "CANCELLED"}
        if progress_cb:
            progress_cb(idx + 1, total_steps, f"Scoring invoice {inv.invoice_number or inv.original_filename}")

        if inv_remaining[inv.id] <= ZERO:
            for txn in credit_txns:
                if txn.is_duplicate or txn_remaining[txn.id] <= ZERO:
                    continue
                if (inv.id, txn.id) in approved_pairs or (inv.id, txn.id) in rejected_pairs:
                    continue
                dup_check = score_invoice_transaction(
                    invoice_id=inv.id,
                    invoice_number=inv.invoice_number,
                    invoice_date=inv.invoice_date,
                    invoice_total=to_decimal(inv.total_amount),
                    invoice_remaining=to_decimal(inv.total_amount),
                    buyer_name=inv.buyer_name,
                    seller_name=inv.seller_name,
                    buyer_gstin=inv.buyer_gstin,
                    seller_gstin=inv.seller_gstin,
                    business_gstin=business.gstin,
                    transaction_id=txn.id,
                    transaction_date=txn.transaction_date,
                    transaction_description=txn.description,
                    transaction_reference=txn.reference_number,
                    transaction_credit=to_decimal(txn.credit_amount),
                    transaction_available=txn_remaining[txn.id],
                    amount_tolerance=to_decimal(rules.amount_tolerance),
                    date_tolerance_days=rules.date_tolerance_days,
                    enable_partial_matching=False,
                    enable_fuzzy_name=rules.enable_fuzzy_name,
                )
                if dup_check and dup_check.proposed_category == "EXACT_MATCH":
                    settled_dup_candidates.append((inv, txn, dup_check))
            continue

        for txn in credit_txns:
            if txn.is_duplicate or txn_remaining[txn.id] <= ZERO:
                continue
            if (inv.id, txn.id) in rejected_pairs or (inv.id, txn.id) in approved_pairs:
                continue

            cand = score_invoice_transaction(
                invoice_id=inv.id,
                invoice_number=inv.invoice_number,
                invoice_date=inv.invoice_date,
                invoice_total=to_decimal(inv.total_amount),
                invoice_remaining=inv_remaining[inv.id],
                buyer_name=inv.buyer_name,
                seller_name=inv.seller_name,
                buyer_gstin=inv.buyer_gstin,
                seller_gstin=inv.seller_gstin,
                business_gstin=business.gstin,
                transaction_id=txn.id,
                transaction_date=txn.transaction_date,
                transaction_description=txn.description,
                transaction_reference=txn.reference_number,
                transaction_credit=to_decimal(txn.credit_amount),
                transaction_available=txn_remaining[txn.id],
                amount_tolerance=to_decimal(rules.amount_tolerance),
                date_tolerance_days=rules.date_tolerance_days,
                enable_partial_matching=rules.enable_partial_matching,
                enable_fuzzy_name=rules.enable_fuzzy_name,
            )
            if cand and cand.confidence_score >= min(rules.min_confidence_probable, 45.0):
                candidates.append(cand)

    # Atomic write phase starts here (no more progress_cb writes to another session!)
    if clear_unreviewed:
        db.query(ReconciliationMatch).filter(
            ReconciliationMatch.business_id == business_id,
            ReconciliationMatch.review_status == "PENDING",
        ).delete(synchronize_session=False)
        db.query(Discrepancy).filter(
            Discrepancy.business_id == business_id,
            Discrepancy.resolution_status == "OPEN",
        ).delete(synchronize_session=False)
        db.flush()

    # Check duplicate invoice numbers within business
    inv_num_groups: dict[str, list[Invoice]] = defaultdict(list)
    for inv in invoices:
        norm = normalize_invoice_number(inv.invoice_number)
        if norm:
            inv_num_groups[norm].append(inv)
    for norm, grp in inv_num_groups.items():
        if len(grp) > 1:
            for inv in grp:
                inv.is_duplicate_number = True
                db.add(
                    Discrepancy(
                        business_id=business_id,
                        invoice_id=inv.id,
                        discrepancy_type="DUPLICATE_INVOICE",
                        expected_amount=to_decimal(inv.total_amount),
                        actual_amount=ZERO,
                        difference_amount=to_decimal(inv.total_amount),
                        description=f"Duplicate invoice number '{inv.invoice_number}' appears {len(grp)} times.",
                        resolution_status="OPEN",
                    )
                )

    for txn in credit_txns:
        if txn.is_duplicate:
            db.add(
                Discrepancy(
                    business_id=business_id,
                    transaction_id=txn.id,
                    discrepancy_type="DUPLICATE_TRANSACTION",
                    expected_amount=ZERO,
                    actual_amount=to_decimal(txn.credit_amount),
                    difference_amount=to_decimal(txn.credit_amount),
                    description=f"Duplicate bank credit transaction detected (ref: {txn.reference_number or 'N/A'}).",
                    resolution_status="OPEN",
                )
            )

    for inv, txn, dup_check in settled_dup_candidates:
        dup_check.evidence["warnings"].append(
            "Invoice is already fully paid. This transaction may be a duplicate payment."
        )
        db.add(
            ReconciliationMatch(
                business_id=business_id,
                invoice_id=inv.id,
                transaction_id=txn.id,
                matched_amount=to_decimal(txn.credit_amount),
                confidence_score=dup_check.confidence_score,
                matching_method="DUPLICATE_DETECTOR",
                match_status="DUPLICATE_PAYMENT",
                review_status="PENDING",
                evidence_json=json.dumps(dup_check.evidence),
            )
        )
        db.add(
            Discrepancy(
                business_id=business_id,
                invoice_id=inv.id,
                transaction_id=txn.id,
                discrepancy_type="DUPLICATE_PAYMENT",
                expected_amount=to_decimal(inv.total_amount),
                actual_amount=to_decimal(txn.credit_amount),
                difference_amount=to_decimal(txn.credit_amount),
                description=(
                    f"Possible duplicate payment of ₹{txn.credit_amount:.2f} for already-settled "
                    f"invoice '{inv.invoice_number}'."
                ),
                evidence_json=json.dumps(dup_check.evidence),
                resolution_status="OPEN",
            )
        )

    # Identify transactions that strongly cite a specific invoice number so unrelated weak matches are suppressed
    strong_ref_txns: dict[int, set[int]] = defaultdict(set)
    for c in candidates:
        if c.evidence.get("score_breakdown", {}).get("reference", 0.0) >= 25.0:
            strong_ref_txns[c.transaction_id].add(c.invoice_id)

    filtered_candidates = [
        c for c in candidates
        if c.transaction_id not in strong_ref_txns
        or c.invoice_id in strong_ref_txns[c.transaction_id]
    ]
    candidates = filtered_candidates

    # Sort descending by confidence score; tie-break EXACT_MATCH first
    priority = {
        "EXACT_MATCH": 5,
        "OVERPAYMENT": 4,
        "STRONG_CANDIDATE": 3,
        "PARTIAL_PAYMENT": 2,
        "MANUAL_REVIEW_REQUIRED": 1,
    }
    candidates.sort(
        key=lambda c: (c.confidence_score, priority.get(c.proposed_category, 0)),
        reverse=True,
    )

    # Reserve virtual balances while assigning matches so we NEVER double-allocate a transaction
    virt_inv_rem = dict(inv_remaining)
    virt_txn_rem = dict(txn_remaining)
    assigned_invoice_ids: set[int] = set()
    assigned_txn_ids: set[int] = set()
    inv_matched_count: dict[int, int] = defaultdict(int)

    stats = {
        "exact_matches": 0,
        "strong_candidates": 0,
        "partial_payments": 0,
        "overpayments": 0,
        "duplicate_alerts": 0,
        "manual_review": 0,
        "unmatched_invoices": 0,
        "unmapped_credits": 0,
        "auto_approved": 0,
    }

    # First pass: exact, strong, overpayment (1-to-1 primary match)
    for cand in candidates:
        if cand.proposed_category == "PARTIAL_PAYMENT":
            continue
        if cand.invoice_id in assigned_invoice_ids or cand.transaction_id in assigned_txn_ids:
            # Check if second exact credit matches an already matched invoice -> potential duplicate payment!
            if (
                cand.invoice_id in assigned_invoice_ids
                and cand.transaction_id not in assigned_txn_ids
                and cand.proposed_category in ("EXACT_MATCH", "STRONG_CANDIDATE")
                and cand.confidence_score >= 70.0
            ):
                assigned_txn_ids.add(cand.transaction_id)
                cand.evidence["warnings"].append(
                    "Another transaction already matches this invoice. Verify for duplicate payment."
                )
                db.add(
                    ReconciliationMatch(
                        business_id=business_id,
                        invoice_id=cand.invoice_id,
                        transaction_id=cand.transaction_id,
                        matched_amount=cand.matched_amount,
                        confidence_score=cand.confidence_score,
                        matching_method="DUPLICATE_DETECTOR",
                        match_status="DUPLICATE_PAYMENT",
                        review_status="PENDING",
                        evidence_json=json.dumps(cand.evidence),
                    )
                )
                inv_obj = next(i for i in invoices if i.id == cand.invoice_id)
                db.add(
                    Discrepancy(
                        business_id=business_id,
                        invoice_id=cand.invoice_id,
                        transaction_id=cand.transaction_id,
                        discrepancy_type="DUPLICATE_PAYMENT",
                        expected_amount=to_decimal(inv_obj.total_amount),
                        actual_amount=cand.matched_amount,
                        difference_amount=cand.matched_amount,
                        description=(
                            f"Potential duplicate payment of ₹{cand.matched_amount:.2f} "
                            f"against invoice '{inv_obj.invoice_number}'."
                        ),
                        evidence_json=json.dumps(cand.evidence),
                        resolution_status="OPEN",
                    )
                )
                stats["duplicate_alerts"] += 1
            continue

        if cand.proposed_category == "STRONG_CANDIDATE" and cand.confidence_score < rules.min_confidence_probable:
            cand.proposed_category = "MANUAL_REVIEW_REQUIRED"

        review_status = "PENDING"
        if (
            rules.auto_approve_exact
            and cand.proposed_category == "EXACT_MATCH"
            and cand.confidence_score >= rules.min_confidence_auto_approve
        ):
            review_status = "APPROVED"
            stats["auto_approved"] += 1

        alloc_amt = min(virt_inv_rem[cand.invoice_id], virt_txn_rem[cand.transaction_id])
        if cand.proposed_category == "OVERPAYMENT":
            alloc_amt = virt_txn_rem[cand.transaction_id]

        db.add(
            ReconciliationMatch(
                business_id=business_id,
                invoice_id=cand.invoice_id,
                transaction_id=cand.transaction_id,
                matched_amount=alloc_amt,
                confidence_score=cand.confidence_score,
                matching_method="AUTO_HYBRID",
                match_status=cand.proposed_category,
                review_status=review_status,
                evidence_json=json.dumps(cand.evidence),
            )
        )

        virt_inv_rem[cand.invoice_id] = max(ZERO, virt_inv_rem[cand.invoice_id] - min(alloc_amt, virt_inv_rem[cand.invoice_id]))
        virt_txn_rem[cand.transaction_id] = max(ZERO, virt_txn_rem[cand.transaction_id] - min(alloc_amt, virt_txn_rem[cand.transaction_id]))
        assigned_invoice_ids.add(cand.invoice_id)
        assigned_txn_ids.add(cand.transaction_id)
        inv_matched_count[cand.invoice_id] += 1

        if cand.proposed_category == "EXACT_MATCH":
            stats["exact_matches"] += 1
        elif cand.proposed_category == "STRONG_CANDIDATE":
            stats["strong_candidates"] += 1
        elif cand.proposed_category == "OVERPAYMENT":
            stats["overpayments"] += 1
            inv_obj = next(i for i in invoices if i.id == cand.invoice_id)
            diff = to_decimal(cand.evidence["transaction_available"]) - to_decimal(cand.evidence["invoice_remaining"])
            db.add(
                Discrepancy(
                    business_id=business_id,
                    invoice_id=cand.invoice_id,
                    transaction_id=cand.transaction_id,
                    discrepancy_type="OVERPAYMENT",
                    expected_amount=to_decimal(cand.evidence["invoice_remaining"]),
                    actual_amount=to_decimal(cand.evidence["transaction_available"]),
                    difference_amount=abs(diff),
                    description=(
                        f"Overpayment of ₹{abs(diff):.2f} detected for invoice "
                        f"'{inv_obj.invoice_number or inv_obj.id}'."
                    ),
                    evidence_json=json.dumps(cand.evidence),
                    resolution_status="OPEN",
                )
            )
        else:
            stats["manual_review"] += 1
            inv_obj = next(i for i in invoices if i.id == cand.invoice_id)
            db.add(
                Discrepancy(
                    business_id=business_id,
                    invoice_id=cand.invoice_id,
                    transaction_id=cand.transaction_id,
                    discrepancy_type="REQUIRES_MANUAL_REVIEW",
                    expected_amount=to_decimal(inv_obj.total_amount),
                    actual_amount=alloc_amt,
                    difference_amount=abs(to_decimal(inv_obj.total_amount) - alloc_amt),
                    description=(
                        f"Uncertain match (score {cand.confidence_score:.0f}%) for invoice "
                        f"'{inv_obj.invoice_number or inv_obj.id}' requires manual verification."
                    ),
                    evidence_json=json.dumps(cand.evidence),
                    resolution_status="OPEN",
                )
            )

    # Second pass: partial payments (allow MULTIPLE partial transactions per invoice!)
    if rules.enable_partial_matching:
        for cand in candidates:
            if cand.proposed_category != "PARTIAL_PAYMENT":
                continue
            if cand.transaction_id in assigned_txn_ids:
                continue
            # Do not attach partial payment to an invoice already matched by an exact/overpayment
            if cand.invoice_id in assigned_invoice_ids and inv_matched_count[cand.invoice_id] > 0:
                if virt_inv_rem[cand.invoice_id] <= ZERO:
                    continue
            if virt_inv_rem[cand.invoice_id] <= ZERO or virt_txn_rem[cand.transaction_id] <= ZERO:
                continue

            alloc_amt = min(virt_inv_rem[cand.invoice_id], virt_txn_rem[cand.transaction_id])
            if alloc_amt <= ZERO:
                continue

            virt_inv_rem[cand.invoice_id] -= alloc_amt
            virt_txn_rem[cand.transaction_id] -= alloc_amt
            assigned_txn_ids.add(cand.transaction_id)
            assigned_invoice_ids.add(cand.invoice_id)
            inv_matched_count[cand.invoice_id] += 1

            cand.evidence["remaining_after_allocation"] = f"{virt_inv_rem[cand.invoice_id]:.2f}"
            db.add(
                ReconciliationMatch(
                    business_id=business_id,
                    invoice_id=cand.invoice_id,
                    transaction_id=cand.transaction_id,
                    matched_amount=alloc_amt,
                    confidence_score=cand.confidence_score,
                    matching_method="AUTO_PARTIAL",
                    match_status="PARTIAL_PAYMENT",
                    review_status="PENDING",
                    evidence_json=json.dumps(cand.evidence),
                )
            )
            stats["partial_payments"] += 1

        # Create one PARTIAL_PAYMENT discrepancy per partially-covered invoice with remaining balance
        partial_inv_ids = {
            c.invoice_id
            for c in candidates
            if c.proposed_category == "PARTIAL_PAYMENT" and c.invoice_id in assigned_invoice_ids
        }
        for inv_id in partial_inv_ids:
            rem = virt_inv_rem[inv_id]
            inv_obj = next(i for i in invoices if i.id == inv_id)
            if rem > Decimal("0.01"):
                paid = to_decimal(inv_obj.total_amount) - rem
                db.add(
                    Discrepancy(
                        business_id=business_id,
                        invoice_id=inv_id,
                        discrepancy_type="PARTIAL_PAYMENT",
                        expected_amount=to_decimal(inv_obj.total_amount),
                        actual_amount=paid,
                        difference_amount=rem,
                        description=(
                            f"Invoice '{inv_obj.invoice_number or inv_obj.id}' partially covered: "
                            f"₹{paid:.2f} matched, ₹{rem:.2f} remaining."
                        ),
                        resolution_status="OPEN",
                    )
                )

    # Third pass: unmatched invoices & unmapped bank credits
    for inv in invoices:
        if inv_remaining[inv.id] > ZERO and inv.id not in assigned_invoice_ids:
            stats["unmatched_invoices"] += 1
            db.add(
                Discrepancy(
                    business_id=business_id,
                    invoice_id=inv.id,
                    discrepancy_type="UNMATCHED_INVOICE",
                    expected_amount=inv_remaining[inv.id],
                    actual_amount=ZERO,
                    difference_amount=inv_remaining[inv.id],
                    description=(
                        f"No matching bank credit found for invoice "
                        f"'{inv.invoice_number or inv.original_filename}' (₹{inv_remaining[inv.id]:.2f})."
                    ),
                    resolution_status="OPEN",
                )
            )

    for txn in credit_txns:
        if txn.is_duplicate:
            continue
        if txn_remaining[txn.id] > ZERO and txn.id not in assigned_txn_ids:
            stats["unmapped_credits"] += 1
            db.add(
                Discrepancy(
                    business_id=business_id,
                    transaction_id=txn.id,
                    discrepancy_type="UNMAPPED_BANK_CREDIT",
                    expected_amount=ZERO,
                    actual_amount=txn_remaining[txn.id],
                    difference_amount=txn_remaining[txn.id],
                    description=(
                        f"Unmapped bank credit of ₹{txn_remaining[txn.id]:.2f} on "
                        f"{txn.transaction_date.strftime('%d-%m-%Y')}: {txn.description[:120]}"
                    ),
                    resolution_status="OPEN",
                )
            )

    db.flush()
    refresh_reconciliation_statuses(db, business_id)
    log_audit(
        db,
        business_id=business_id,
        action="RECONCILIATION_COMPLETED",
        entity_type="business",
        entity_id=business_id,
        details=json.dumps(stats),
    )
    db.commit()
    return stats
