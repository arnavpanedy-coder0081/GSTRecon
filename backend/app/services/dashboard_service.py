"""Dashboard analytics service backed strictly by real SQLite records."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.money import ZERO, to_decimal
from app.models.entities import (
    AuditLog,
    Discrepancy,
    Invoice,
    ReconciliationMatch,
    Transaction,
)


def get_dashboard_metrics(db: Session, business_id: int) -> dict[str, Any]:
    invoices = db.query(Invoice).filter(Invoice.business_id == business_id).all()
    txns = db.query(Transaction).filter(Transaction.business_id == business_id).all()
    matches = db.query(ReconciliationMatch).filter(ReconciliationMatch.business_id == business_id).all()
    discrepancies = db.query(Discrepancy).filter(Discrepancy.business_id == business_id).all()

    total_invoices = len(invoices)
    total_transactions = len(txns)
    credit_txns = [t for t in txns if to_decimal(t.credit_amount) > ZERO]

    matched_invoices = sum(1 for i in invoices if i.reconciliation_status == "MATCHED")
    partial_payments = sum(
        1 for i in invoices if i.reconciliation_status in ("PARTIAL_PAYMENT", "PARTIAL_CANDIDATE")
    )
    overpaid_invoices = sum(
        1 for i in invoices if i.reconciliation_status in ("OVERPAID", "OVERPAYMENT_CANDIDATE")
    )
    unmatched_invoices = sum(1 for i in invoices if i.reconciliation_status == "UNMATCHED")
    pending_review_invoices = sum(
        1 for i in invoices if i.reconciliation_status in ("PENDING_REVIEW", "DUPLICATE_ALERT")
    )

    duplicate_transactions = sum(1 for t in txns if t.is_duplicate)
    duplicate_alerts = sum(
        1 for d in discrepancies if d.discrepancy_type in ("DUPLICATE_TRANSACTION", "DUPLICATE_PAYMENT", "DUPLICATE_INVOICE")
        and d.resolution_status != "DISMISSED"
    )
    unmapped_credits = sum(
        1 for t in credit_txns if t.reconciliation_status == "UNMAPPED" and not t.is_duplicate
    )

    total_invoiced_amount = sum((to_decimal(i.total_amount) for i in invoices), ZERO)
    total_reconciled_amount = sum(
        (to_decimal(m.matched_amount) for m in matches if m.review_status == "APPROVED"),
        ZERO,
    )
    total_pending_match_amount = sum(
        (to_decimal(m.matched_amount) for m in matches if m.review_status == "PENDING"),
        ZERO,
    )
    total_discrepancy_amount = sum(
        (
            to_decimal(d.difference_amount)
            for d in discrepancies
            if d.resolution_status in ("OPEN", "IN_REVIEW")
        ),
        ZERO,
    )
    total_credit_amount = sum((to_decimal(t.credit_amount) for t in credit_txns if not t.is_duplicate), ZERO)
    total_debit_amount = sum((to_decimal(t.debit_amount) for t in txns if not t.is_duplicate), ZERO)

    reconciliation_pct = (
        round((matched_invoices / total_invoices) * 100.0, 1) if total_invoices > 0 else 0.0
    )

    # Monthly transaction & invoice summary
    monthly: dict[str, dict[str, Decimal | int]] = defaultdict(
        lambda: {"credits": ZERO, "debits": ZERO, "invoiced": ZERO, "txn_count": 0}
    )
    for t in txns:
        if t.is_duplicate:
            continue
        key = t.transaction_date.strftime("%Y-%m")
        monthly[key]["credits"] = Decimal(monthly[key]["credits"]) + to_decimal(t.credit_amount)
        monthly[key]["debits"] = Decimal(monthly[key]["debits"]) + to_decimal(t.debit_amount)
        monthly[key]["txn_count"] = int(monthly[key]["txn_count"]) + 1

    for inv in invoices:
        if inv.invoice_date:
            key = inv.invoice_date.strftime("%Y-%m")
            monthly[key]["invoiced"] = Decimal(monthly[key]["invoiced"]) + to_decimal(inv.total_amount)

    monthly_summary = [
        {
            "month": k,
            "credits": float(v["credits"]),
            "debits": float(v["debits"]),
            "invoiced": float(v["invoiced"]),
            "txn_count": int(v["txn_count"]),
        }
        for k, v in sorted(monthly.items())[-12:]
    ]

    # Matched vs Unmatched breakdown
    status_breakdown = [
        {"name": "Matched", "value": matched_invoices},
        {"name": "Partial", "value": partial_payments},
        {"name": "Pending Review", "value": pending_review_invoices},
        {"name": "Overpaid", "value": overpaid_invoices},
        {"name": "Unmatched", "value": unmatched_invoices},
    ]

    # Discrepancy distribution
    disc_counts: dict[str, int] = defaultdict(int)
    for d in discrepancies:
        if d.resolution_status != "DISMISSED":
            disc_counts[d.discrepancy_type] += 1
    discrepancy_distribution = [
        {"type": k, "count": v}
        for k, v in sorted(disc_counts.items(), key=lambda x: x[1], reverse=True)
    ]

    # Payment reconciliation overview
    unreconciled_amount = max(ZERO, total_invoiced_amount - total_reconciled_amount)
    reconciliation_overview = [
        {"name": "Reconciled", "amount": float(total_reconciled_amount)},
        {"name": "Pending Review", "amount": float(total_pending_match_amount)},
        {"name": "Outstanding", "amount": float(unreconciled_amount)},
    ]

    # Recent activity from audit logs
    recent_logs = (
        db.query(AuditLog)
        .filter((AuditLog.business_id == business_id) | (AuditLog.business_id.is_(None)))
        .order_by(AuditLog.created_at.desc())
        .limit(12)
        .all()
    )
    recent_activity = [
        {
            "id": log.id,
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": log.entity_id,
            "details": log.details,
            "created_at": log.created_at.isoformat(),
        }
        for log in recent_logs
    ]

    return {
        "business_id": business_id,
        "kpis": {
            "total_invoices": total_invoices,
            "total_transactions": total_transactions,
            "matched_invoices": matched_invoices,
            "unmatched_invoices": unmatched_invoices,
            "partial_payments": partial_payments,
            "overpaid_invoices": overpaid_invoices,
            "pending_review_invoices": pending_review_invoices,
            "duplicate_transactions": duplicate_transactions,
            "duplicate_alerts": duplicate_alerts,
            "unmapped_credits": unmapped_credits,
            "reconciliation_percentage": reconciliation_pct,
            "total_invoiced_amount": f"{total_invoiced_amount:.2f}",
            "total_credit_amount": f"{total_credit_amount:.2f}",
            "total_debit_amount": f"{total_debit_amount:.2f}",
            "total_reconciled_amount": f"{total_reconciled_amount:.2f}",
            "total_discrepancy_amount": f"{total_discrepancy_amount:.2f}",
            "open_discrepancies": sum(1 for d in discrepancies if d.resolution_status in ("OPEN", "IN_REVIEW")),
        },
        "charts": {
            "reconciliation_overview": reconciliation_overview,
            "monthly_summary": monthly_summary,
            "matched_vs_unmatched": status_breakdown,
            "discrepancy_distribution": discrepancy_distribution,
        },
        "recent_activity": recent_activity,
    }
