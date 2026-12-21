"""End-to-end API integration tests covering full GSTRecon lifecycle."""

from __future__ import annotations

import io
import time
from decimal import Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.core.config import settings


def _build_pdf_bytes(inv_no: str, inv_date: str, taxable: str, cgst: str, sgst: str, total: str, buyer: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.drawString(50, 760, "TAX INVOICE")
    c.drawString(50, 730, "Seller: Zenith Software Pvt Ltd")
    c.drawString(50, 710, "GSTIN: 27AABCU9603R1ZM")
    c.drawString(50, 680, f"Invoice No: {inv_no}")
    c.drawString(50, 660, f"Invoice Date: {inv_date}")
    c.drawString(50, 635, f"Bill To: {buyer}")
    c.drawString(50, 600, f"Taxable Amount: INR {taxable}")
    c.drawString(50, 580, f"CGST: INR {cgst}")
    c.drawString(50, 560, f"SGST: INR {sgst}")
    c.drawString(50, 530, f"Grand Total: INR {total}")
    c.save()
    return buf.getvalue()


def _wait_for_job(client, job_id: int, timeout: float = 10.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = client.get(f"/api/v1/jobs/{job_id}")
        assert r.status_code == 200
        data = r.json()
        if data["job_status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            return data
        time.sleep(0.1)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_full_end_to_end_workflow(client):
    # 1. Health check
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # 2. Create business
    b_res = client.post(
        "/api/v1/businesses",
        json={
            "business_name": "Zenith Software Pvt Ltd",
            "gstin": "27AABCU9603R1ZM",
            "email": "accounts@zenith.in",
        },
    )
    assert b_res.status_code == 201
    biz_id = b_res.json()["id"]

    # 3. Upload 2 PDF invoices (bulk)
    pdf1 = _build_pdf_bytes("INV-2026-011", "01-04-2026", "50,000.00", "4,500.00", "4,500.00", "59,000.00", "Gamma Corp")
    pdf2 = _build_pdf_bytes("INV-2026-012", "02-04-2026", "10,000.00", "900.00", "900.00", "11,800.00", "Delta Systems")
    up = client.post(
        "/api/v1/invoices/upload",
        data={"business_id": str(biz_id), "category": "Sales"},
        files=[
            ("files", ("inv11.pdf", pdf1, "application/pdf")),
            ("files", ("inv12.pdf", pdf2, "application/pdf")),
        ],
    )
    assert up.status_code == 202
    assert up.json()["accepted"] == 2
    job = _wait_for_job(client, up.json()["job_id"])
    assert job["job_status"] == "COMPLETED"

    # Duplicate PDF upload blocked cleanly
    dup_up = client.post(
        "/api/v1/invoices/upload",
        data={"business_id": str(biz_id)},
        files=[("files", ("inv11_copy.pdf", pdf1, "application/pdf"))],
    )
    assert dup_up.status_code == 202
    assert dup_up.json()["duplicates"] == 1

    # Verify extraction
    invs = client.get(f"/api/v1/invoices?business_id={biz_id}").json()
    assert len(invs) == 2
    inv_by_num = {i["invoice_number"]: i for i in invs}
    assert "INV-2026-011" in inv_by_num
    assert inv_by_num["INV-2026-011"]["total_amount"] == "59000.00"

    # PDF preview endpoint works
    preview = client.get(f"/api/v1/invoices/{inv_by_num['INV-2026-011']['id']}/file")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "application/pdf"

    # 4. Upload & import CSV bank statement
    csv_bytes = (
        "Date,Description,Reference,Debit,Credit,Balance\n"
        "05-04-2026,NEFT GAMMA CORP INV-2026-011,UTR5001,,59000.00,159000.00\n"
        "08-04-2026,RTGS COMBINED PAY,UTR5002,,11800.00,170800.00\n"
        "10-04-2026,MISC BANK INTEREST,INT09,,150.00,170950.00\n"
    ).encode("utf-8")
    st_up = client.post(
        "/api/v1/statements/upload",
        data={"business_id": str(biz_id), "bank_name": "ICICI"},
        files={"file": ("icici.csv", csv_bytes, "text/csv")},
    )
    assert st_up.status_code == 201
    st_id = st_up.json()["statement_id"]

    imp = client.post(
        f"/api/v1/statements/{st_id}/import",
        json={
            "transaction_date": "Date",
            "description": "Description",
            "reference_number": "Reference",
            "debit_amount": "Debit",
            "credit_amount": "Credit",
            "balance": "Balance",
        },
    )
    assert imp.status_code == 200
    assert imp.json()["imported_rows"] == 3

    # 5. Start reconciliation
    rec_start = client.post("/api/v1/reconciliation/start", json={"business_id": biz_id})
    assert rec_start.status_code == 202
    rec_job = _wait_for_job(client, rec_start.json()["id"])
    assert rec_job["job_status"] == "COMPLETED"

    # 6. Approve exact match
    matches = client.get(f"/api/v1/reconciliation/results?business_id={biz_id}").json()
    assert len(matches) >= 1
    exact = next(m for m in matches if m["invoice_number"] == "INV-2026-011")
    assert exact["match_status"] == "EXACT_MATCH"
    appr = client.post(f"/api/v1/reconciliation/matches/{exact['id']}/approve", json={"notes": "Verified"})
    assert appr.status_code == 200
    assert appr.json()["review_status"] == "APPROVED"

    # Double allocation prevention test
    inv12_id = inv_by_num["INV-2026-012"]["id"]
    over_alloc = client.post(
        "/api/v1/reconciliation/matches/manual",
        json={
            "business_id": biz_id,
            "invoice_id": inv12_id,
            "transaction_id": exact["transaction_id"],
            "matched_amount": "5000.00",
        },
    )
    assert over_alloc.status_code == 409

    # 7. Dashboard reflects real DB values
    dash = client.get(f"/api/v1/dashboard/{biz_id}").json()
    assert dash["kpis"]["total_invoices"] == 2
    assert dash["kpis"]["matched_invoices"] >= 1
    assert Decimal(dash["kpis"]["total_reconciled_amount"]) >= Decimal("59000.00")

    # 8. Export PDF, CSV, Excel reports
    for endpoint, expected_magic in (
        ("/api/v1/reports/export/pdf", b"%PDF"),
        ("/api/v1/reports/export/csv", b"\xef\xbb\xbfGSTRecon"),
        ("/api/v1/reports/export/excel", b"PK"),
    ):
        r = client.post(endpoint, json={"business_id": biz_id})
        assert r.status_code == 200
        assert r.content.startswith(expected_magic)

    # 9. Backup & restore verification
    bk = client.post("/api/v1/system/backup")
    assert bk.status_code == 200
    bk_name = bk.json()["filename"]
    bk_dl = client.get(f"/api/v1/system/backups/{bk_name}/download")
    assert bk_dl.status_code == 200
    assert bk_dl.content.startswith(b"PK")

    # Restore from backup archive
    rest = client.post(
        "/api/v1/system/restore",
        files={"file": (bk_name, bk_dl.content, "application/zip")},
    )
    assert rest.status_code == 200
    assert rest.json()["restored"] is True
    assert client.get(f"/api/v1/businesses/{biz_id}").status_code == 200


def test_auth_token_enforcement(client):
    settings.auth_token = "local-secret-token"
    try:
        # Health stays accessible
        assert client.get("/api/v1/health").status_code == 200
        # Protected route rejects missing/bad token
        assert client.get("/api/v1/businesses").status_code == 401
        assert client.get("/api/v1/businesses", headers={"X-GSTRecon-Token": "bad"}).status_code == 401
        assert client.get("/api/v1/businesses", headers={"X-GSTRecon-Token": "local-secret-token"}).status_code == 200
    finally:
        settings.auth_token = None
