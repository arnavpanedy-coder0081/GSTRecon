"""Tests for reconciliation engine accuracy, partial payments, duplicates, and over-allocation guards."""

from datetime import date
from decimal import Decimal

from app.database.session import session_scope
from app.models.entities import BankStatement, Business, Invoice, ReconciliationMatch, Transaction
from app.reconciliation.engine import run_reconciliation


def _seed_business(db):
    biz = Business(business_name="Apex Cloud Solutions", gstin="27AABCU9603R1ZM")
    db.add(biz)
    db.flush()
    st = BankStatement(
        business_id=biz.id,
        bank_name="HDFC",
        statement_name="april.csv",
        file_path="april.csv",
        file_hash="hash_april_001",
        import_status="IMPORTED",
    )
    db.add(st)
    db.flush()
    return biz, st


def test_reconciliation_exact_partial_overpayment_duplicate_unmatched(isolated_env):
    with session_scope() as db:
        biz, st = _seed_business(db)

        inv_exact = Invoice(
            business_id=biz.id, invoice_number="INV-2026-101", invoice_date=date(2026, 4, 1),
            buyer_name="Nova Retail Pvt Ltd", total_amount=Decimal("118000.00"),
            original_filename="101.pdf", file_path="101.pdf", file_hash="h101", extraction_status="EXTRACTED",
        )
        inv_partial = Invoice(
            business_id=biz.id, invoice_number="INV-2026-102", invoice_date=date(2026, 4, 2),
            buyer_name="Bluewave Traders", total_amount=Decimal("50000.00"),
            original_filename="102.pdf", file_path="102.pdf", file_hash="h102", extraction_status="EXTRACTED",
        )
        inv_over = Invoice(
            business_id=biz.id, invoice_number="INV-2026-103", invoice_date=date(2026, 4, 3),
            buyer_name="Orbit Logistics", total_amount=Decimal("20000.00"),
            original_filename="103.pdf", file_path="103.pdf", file_hash="h103", extraction_status="EXTRACTED",
        )
        inv_unmatched = Invoice(
            business_id=biz.id, invoice_number="INV-2026-104", invoice_date=date(2026, 4, 4),
            buyer_name="Silent Corp", total_amount=Decimal("15000.00"),
            original_filename="104.pdf", file_path="104.pdf", file_hash="h104", extraction_status="EXTRACTED",
        )
        db.add_all([inv_exact, inv_partial, inv_over, inv_unmatched])
        db.flush()

        txns = [
            # Exact match for INV-2026-101
            Transaction(
                business_id=biz.id, statement_id=st.id, transaction_date=date(2026, 4, 5),
                description="NEFT/CR/INV-2026-101/NOVA RETAIL", reference_number="UTR001",
                credit_amount=Decimal("118000.00"), transaction_hash="t1",
            ),
            # Potential duplicate payment for INV-2026-101
            Transaction(
                business_id=biz.id, statement_id=st.id, transaction_date=date(2026, 4, 6),
                description="NEFT/CR/INV-2026-101/NOVA RETAIL", reference_number="UTR002",
                credit_amount=Decimal("118000.00"), transaction_hash="t2",
            ),
            # Two partial payments summing to 45,000 against 50,000 invoice (5,000 remaining)
            Transaction(
                business_id=biz.id, statement_id=st.id, transaction_date=date(2026, 4, 7),
                description="IMPS PART 1 INV-2026-102 BLUEWAVE", reference_number="UTR003",
                credit_amount=Decimal("30000.00"), transaction_hash="t3",
            ),
            Transaction(
                business_id=biz.id, statement_id=st.id, transaction_date=date(2026, 4, 9),
                description="IMPS PART 2 INV-2026-102 BLUEWAVE", reference_number="UTR004",
                credit_amount=Decimal("15000.00"), transaction_hash="t4",
            ),
            # Overpayment for INV-2026-103 (21,500 vs 20,000)
            Transaction(
                business_id=biz.id, statement_id=st.id, transaction_date=date(2026, 4, 10),
                description="RTGS INV-2026-103 ORBIT LOGISTICS", reference_number="UTR005",
                credit_amount=Decimal("21500.00"), transaction_hash="t5",
            ),
            # Unmapped credit
            Transaction(
                business_id=biz.id, statement_id=st.id, transaction_date=date(2026, 4, 12),
                description="INTEREST CREDIT", reference_number="INT001",
                credit_amount=Decimal("420.50"), transaction_hash="t6",
            ),
        ]
        db.add_all(txns)
        db.flush()

        stats = run_reconciliation(db, biz.id)
        assert stats["exact_matches"] == 1
        assert stats["duplicate_alerts"] == 1
        assert stats["partial_payments"] == 2
        assert stats["overpayments"] == 1
        assert stats["unmatched_invoices"] == 1
        assert stats["unmapped_credits"] == 1

        # Verify uncertain/proposed matches are NOT auto-approved by default
        matches = db.query(ReconciliationMatch).filter(ReconciliationMatch.business_id == biz.id).all()
        assert all(m.review_status == "PENDING" for m in matches)

        # Verify exact partial payment sum math
        partials = [m for m in matches if m.invoice_id == inv_partial.id and m.match_status == "PARTIAL_PAYMENT"]
        assert sum(m.matched_amount for m in partials) == Decimal("45000.00")
