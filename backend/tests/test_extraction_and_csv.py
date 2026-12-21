"""Tests for PDF extraction, GSTIN checksum, and bank CSV parsing."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.extraction.patterns import parse_date_string, validate_gstin_checksum
from app.extraction.pdf_extractor import extract_invoice_from_pdf
from app.schemas.dto import ColumnMapping
from app.services.csv_processor import parse_statement_with_mapping, read_statement_dataframe, suggest_column_mapping


def _make_gst_invoice_pdf(path: Path, inv_no: str, inv_date: str, taxable: str, cgst: str, sgst: str, total: str, buyer: str):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 780, "TAX INVOICE")
    c.setFont("Helvetica", 11)
    c.drawString(50, 745, "Seller: Apex Cloud Solutions Pvt Ltd")
    c.drawString(50, 725, "GSTIN: 27AABCU9603R1ZM")
    c.drawString(50, 695, f"Invoice No: {inv_no}")
    c.drawString(50, 675, f"Invoice Date: {inv_date}")
    c.drawString(50, 655, "Due Date: 30-04-2026")
    c.drawString(50, 625, f"Bill To: {buyer}")
    c.drawString(50, 605, "Buyer GSTIN: 29ABCDE1234F1Z5")
    c.drawString(50, 560, f"Taxable Amount: INR {taxable}")
    c.drawString(50, 540, f"CGST @ 9%: INR {cgst}")
    c.drawString(50, 520, f"SGST @ 9%: INR {sgst}")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 490, f"Grand Total: INR {total}")
    c.save()


def test_gstin_checksum_and_date_parsing():
    # Official GST portal specimen valid GSTIN & mutated invalid check digit
    assert validate_gstin_checksum("27AAPFU0939F1ZV") is True
    assert validate_gstin_checksum("27AAPFU0939F1ZX") is False
    assert parse_date_string("05-04-2026") == date(2026, 4, 5)
    assert parse_date_string("05/04/2026") == date(2026, 4, 5)
    assert parse_date_string("2026-04-05") == date(2026, 4, 5)
    assert parse_date_string("05 Apr 2026") == date(2026, 4, 5)


def test_digital_pdf_extraction(tmp_path: Path):
    pdf_path = tmp_path / "inv_001.pdf"
    _make_gst_invoice_pdf(
        pdf_path,
        inv_no="INV-2026-001",
        inv_date="01-04-2026",
        taxable="1,00,000.00",
        cgst="9,000.00",
        sgst="9,000.00",
        total="1,18,000.00",
        buyer="Nova Retail Pvt Ltd",
    )
    res = extract_invoice_from_pdf(pdf_path, run_ocr=False)
    assert res.extraction_status == "EXTRACTED"
    assert res.invoice_number == "INV-2026-001"
    assert res.invoice_date == date(2026, 4, 1)
    assert res.due_date == date(2026, 4, 30)
    assert res.taxable_amount == Decimal("100000.00")
    assert res.cgst_amount == Decimal("9000.00")
    assert res.sgst_amount == Decimal("9000.00")
    assert res.total_amount == Decimal("118000.00")
    assert res.seller_gstin == "27AABCU9603R1ZM"
    assert res.extraction_confidence >= 85.0


def test_blank_scanned_pdf_does_not_fabricate_data(tmp_path: Path):
    pdf_path = tmp_path / "scanned_empty.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    c.showPage()
    c.save()
    res = extract_invoice_from_pdf(pdf_path, run_ocr=True)
    assert res.extraction_status == "NEEDS_MANUAL_REVIEW"
    assert res.invoice_number is None
    assert res.total_amount == Decimal("0.00")
    assert len(res.extraction_notes) > 0


def test_csv_with_banner_rows_and_duplicates(tmp_path: Path):
    csv_path = tmp_path / "hdfc.csv"
    csv_path.write_text(
        "HDFC Bank Statement\n"
        "Account: XXXX1234\n"
        "\n"
        "Date,Narration,Chq/Ref No,Withdrawal Amt,Deposit Amt,Closing Balance\n"
        "05-04-2026,NEFT/CR/INV-2026-001/NOVA RETAIL,UTR1001,,118000.00,250000.00\n"
        "06-04-2026,UPI/RENT PAYMENT,UTR1002,25000.00,,225000.00\n"
        "INVALID_ROW,Bad Date Entry,UTR1003,,500.00,225500.00\n",
        encoding="utf-8",
    )
    df, delim, enc = read_statement_dataframe(csv_path)
    assert delim == ","
    assert "Narration" in df.columns
    suggested = suggest_column_mapping(list(df.columns))
    assert suggested["transaction_date"] == "Date"
    assert suggested["credit_amount"] == "Deposit Amt"
    assert suggested["debit_amount"] == "Withdrawal Amt"

    mapping = ColumnMapping(
        transaction_date="Date",
        description="Narration",
        reference_number="Chq/Ref No",
        debit_amount="Withdrawal Amt",
        credit_amount="Deposit Amt",
        balance="Closing Balance",
    )
    parsed = parse_statement_with_mapping(csv_path, business_id=1, mapping=mapping)
    assert len(parsed.valid_rows) == 2
    assert len(parsed.errors) == 1
    assert parsed.valid_rows[0].credit_amount == Decimal("118000.00")
    assert parsed.valid_rows[1].debit_amount == Decimal("25000.00")


def test_csv_semicolon_single_amount_drcr(tmp_path: Path):
    csv_path = tmp_path / "semi.csv"
    csv_path.write_text(
        "Txn Date;Details;Ref;Amount;Type\n"
        "2026-04-10;IMPS INV-2026-002;REF99;50,000.00;CR\n"
        "2026-04-11;Bank Charges;REF100;295.00;DR\n",
        encoding="utf-8-sig",
    )
    df, delim, _ = read_statement_dataframe(csv_path)
    assert delim == ";"
    mapping = ColumnMapping(
        transaction_date="Txn Date",
        description="Details",
        reference_number="Ref",
        amount="Amount",
        type_column="Type",
    )
    parsed = parse_statement_with_mapping(csv_path, business_id=1, mapping=mapping)
    assert len(parsed.valid_rows) == 2
    assert parsed.valid_rows[0].credit_amount == Decimal("50000.00")
    assert parsed.valid_rows[1].debit_amount == Decimal("295.00")
