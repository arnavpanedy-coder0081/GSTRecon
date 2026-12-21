"""Aggregates real database records into structured reconciliation report datasets."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.money import ZERO, to_decimal
from app.models.entities import Business, Discrepancy, Invoice, ReconciliationMatch, Transaction
from app.reconciliation.engine import get_allocated_by_invoice


def build_report_data(
    db: Session,
    business_id: int,
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
) -> dict[str, Any]:
    business = db.query(Business).filter(Business.id == business_id).first()
    if business is None:
        raise ValueError(f"Business {business_id} not found.")

    inv_q = db.query(Invoice).filter(Invoice.business_id == business_id)
    if period_start:
        inv_q = inv_q.filter((Invoice.invoice_date >= period_start) | (Invoice.invoice_date.is_(None)))
    if period_end:
        inv_q = inv_q.filter((Invoice.invoice_date <= period_end) | (Invoice.invoice_date.is_(None)))
    invoices = inv_q.order_by(Invoice.invoice_date.asc()).all()
    inv_map = {i.id: i for i in invoices}

    txn_q = db.query(Transaction).filter(Transaction.business_id == business_id)
    if period_start:
        txn_q = txn_q.filter(Transaction.transaction_date >= period_start)
    if period_end:
        txn_q = txn_q.filter(Transaction.transaction_date <= period_end)
    transactions = txn_q.order_by(Transaction.transaction_date.asc()).all()
    txn_map = {t.id: t for t in transactions}

    matches = db.query(ReconciliationMatch).filter(ReconciliationMatch.business_id == business_id).all()
    discrepancies = db.query(Discrepancy).filter(Discrepancy.business_id == business_id).all()

    allocated_map = get_allocated_by_invoice(db, business_id, approved_only=True)

    # Filter matches to period records if specified
    scoped_matches = [
        m for m in matches
        if (m.invoice_id in inv_map or m.invoice_id is None)
        and (m.transaction_id in txn_map or m.transaction_id is None)
    ]

    matched_rows = []
    partial_rows = []
    overpayment_rows = []
    manual_adjustments = []

    for m in scoped_matches:
        inv = inv_map.get(m.invoice_id) if m.invoice_id else None
        txn = txn_map.get(m.transaction_id) if m.transaction_id else None
        row = {
            "match_id": m.id,
            "invoice_number": inv.invoice_number if inv else "",
            "invoice_date": inv.invoice_date.strftime("%d-%m-%Y") if inv and inv.invoice_date else "",
            "party_name": (inv.buyer_name or inv.seller_name or "") if inv else "",
            "invoice_amount": f"{to_decimal(inv.total_amount):.2f}" if inv else "0.00",
            "transaction_date": txn.transaction_date.strftime("%d-%m-%Y") if txn else "",
            "reference_number": (txn.reference_number or "") if txn else "",
            "description": (txn.description or "") if txn else "",
            "matched_amount": f"{to_decimal(m.matched_amount):.2f}",
            "confidence_score": round(m.confidence_score, 1),
            "matching_method": m.matching_method,
            "match_status": m.match_status,
            "review_status": m.review_status,
            "notes": m.notes or "",
        }
        if m.review_status == "APPROVED" and m.match_status in ("EXACT_MATCH", "STRONG_CANDIDATE", "MANUAL_MATCH"):
            matched_rows.append(row)
        if m.match_status == "PARTIAL_PAYMENT":
            if inv:
                rem = max(ZERO, to_decimal(inv.total_amount) - allocated_map.get(inv.id, ZERO))
                row["remaining_amount"] = f"{rem:.2f}"
            else:
                row["remaining_amount"] = "0.00"
            partial_rows.append(row)
        if m.match_status == "OVERPAYMENT":
            overpayment_rows.append(row)
        if m.matching_method in ("MANUAL", "MANUAL_MULTI_ALLOC") or m.notes:
            manual_adjustments.append(row)

    unmatched_invoices = [
        {
            "invoice_id": i.id,
            "invoice_number": i.invoice_number or i.original_filename,
            "invoice_date": i.invoice_date.strftime("%d-%m-%Y") if i.invoice_date else "",
            "seller_name": i.seller_name or "",
            "buyer_name": i.buyer_name or "",
            "gstin": i.buyer_gstin or i.seller_gstin or "",
            "taxable_amount": f"{to_decimal(i.taxable_amount):.2f}",
            "gst_total": f"{(to_decimal(i.cgst_amount) + to_decimal(i.sgst_amount) + to_decimal(i.igst_amount)):.2f}",
            "total_amount": f"{to_decimal(i.total_amount):.2f}",
            "remaining_amount": f"{max(ZERO, to_decimal(i.total_amount) - allocated_map.get(i.id, ZERO)):.2f}",
            "status": i.reconciliation_status,
        }
        for i in invoices
        if i.reconciliation_status in ("UNMATCHED", "PENDING_REVIEW")
    ]

    duplicate_transactions = [
        {
            "transaction_id": t.id,
            "date": t.transaction_date.strftime("%d-%m-%Y"),
            "reference_number": t.reference_number or "",
            "description": t.description,
            "debit_amount": f"{to_decimal(t.debit_amount):.2f}",
            "credit_amount": f"{to_decimal(t.credit_amount):.2f}",
            "reason": "Duplicate imported transaction fingerprint",
        }
        for t in transactions
        if t.is_duplicate
    ]
    # Also include duplicate payment alerts
    for m in scoped_matches:
        if m.match_status == "DUPLICATE_PAYMENT":
            txn = txn_map.get(m.transaction_id) if m.transaction_id else None
            inv = inv_map.get(m.invoice_id) if m.invoice_id else None
            duplicate_transactions.append({
                "transaction_id": txn.id if txn else "",
                "date": txn.transaction_date.strftime("%d-%m-%Y") if txn else "",
                "reference_number": txn.reference_number if txn and txn.reference_number else "",
                "description": txn.description if txn else "",
                "debit_amount": "0.00",
                "credit_amount": f"{to_decimal(m.matched_amount):.2f}",
                "reason": f"Potential duplicate payment for invoice {inv.invoice_number if inv else m.invoice_id}",
            })

    unmapped_credits = [
        {
            "transaction_id": t.id,
            "date": t.transaction_date.strftime("%d-%m-%Y"),
            "reference_number": t.reference_number or "",
            "description": t.description,
            "credit_amount": f"{to_decimal(t.credit_amount):.2f}",
            "status": t.reconciliation_status,
        }
        for t in transactions
        if to_decimal(t.credit_amount) > ZERO and not t.is_duplicate and t.reconciliation_status == "UNMAPPED"
    ]

    total_invoiced = sum((to_decimal(i.total_amount) for i in invoices), ZERO)
    total_reconciled = sum(
        (to_decimal(m.matched_amount) for m in scoped_matches if m.review_status == "APPROVED"),
        ZERO,
    )
    total_discrepancy = sum(
        (to_decimal(d.difference_amount) for d in discrepancies if d.resolution_status in ("OPEN", "IN_REVIEW")),
        ZERO,
    )

    period_label = "All Dates"
    if period_start and period_end:
        period_label = f"{period_start.strftime('%d-%m-%Y')} to {period_end.strftime('%d-%m-%Y')}"
    elif period_start:
        period_label = f"From {period_start.strftime('%d-%m-%Y')}"
    elif period_end:
        period_label = f"Up to {period_end.strftime('%d-%m-%Y')}"

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%d-%m-%Y %H:%M UTC"),
        "period_label": period_label,
        "business": {
            "id": business.id,
            "name": business.business_name,
            "gstin": business.gstin or "N/A",
            "email": business.email or "",
            "phone": business.phone or "",
            "address": business.address or "",
        },
        "summary": {
            "total_invoices": len(invoices),
            "total_transactions": len(transactions),
            "matched_count": len(matched_rows),
            "unmatched_count": len(unmatched_invoices),
            "partial_count": len(partial_rows),
            "overpayment_count": len(overpayment_rows),
            "duplicate_count": len(duplicate_transactions),
            "unmapped_credits_count": len(unmapped_credits),
            "manual_adjustments_count": len(manual_adjustments),
            "total_invoiced_amount": f"{total_invoiced:.2f}",
            "total_reconciled_amount": f"{total_reconciled:.2f}",
            "total_discrepancy_amount": f"{total_discrepancy:.2f}",
        },
        "matched_invoices": matched_rows,
        "unmatched_invoices": unmatched_invoices,
        "partial_payments": partial_rows,
        "duplicate_transactions": duplicate_transactions,
        "unmapped_credits": unmapped_credits,
        "overpayments": overpayment_rows,
        "manual_adjustments": manual_adjustments,
        "discrepancies": [
            {
                "id": d.id,
                "type": d.discrepancy_type,
                "expected_amount": f"{to_decimal(d.expected_amount):.2f}",
                "actual_amount": f"{to_decimal(d.actual_amount):.2f}",
                "difference_amount": f"{to_decimal(d.difference_amount):.2f}",
                "status": d.resolution_status,
                "description": d.description,
                "notes": d.resolution_notes or "",
            }
            for d in discrepancies
        ],
    }
