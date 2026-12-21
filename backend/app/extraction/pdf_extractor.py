"""PyMuPDF + OCR invoice extraction engine with confidence scoring."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Optional

from app.core.money import ZERO, to_decimal
from app.extraction.ocr import ocr_pdf_pages
from app.extraction.patterns import (
    BUYER_LABEL_PATTERNS,
    CGST_PATTERNS,
    DUE_DATE_PATTERNS,
    IGST_PATTERNS,
    INVOICE_DATE_PATTERNS,
    SELLER_LABEL_PATTERNS,
    SGST_PATTERNS,
    TAXABLE_PATTERNS,
    TOTAL_PATTERNS,
    extract_first_amount,
    extract_gstins,
    extract_invoice_number,
    extract_party_name,
    parse_date_string,
    validate_gstin_checksum,
)

logger = logging.getLogger("gstrecon.extraction")

MIN_EMBEDDED_ALNUM_CHARS = 40


@dataclass
class ExtractedInvoiceData:
    invoice_number: Optional[str] = None
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    seller_name: Optional[str] = None
    buyer_name: Optional[str] = None
    seller_gstin: Optional[str] = None
    buyer_gstin: Optional[str] = None
    taxable_amount: Decimal = ZERO
    cgst_amount: Decimal = ZERO
    sgst_amount: Decimal = ZERO
    igst_amount: Decimal = ZERO
    total_amount: Decimal = ZERO
    extraction_status: str = "NEEDS_MANUAL_REVIEW"
    extraction_method: str = "PYMUPDF"
    extraction_confidence: float = 0.0
    extraction_notes: list[str] = field(default_factory=list)
    raw_text: str = ""


def _extract_embedded_text(pdf_path: Path) -> str:
    import pymupdf

    chunks: list[str] = []
    with pymupdf.open(str(pdf_path)) as doc:
        for page in doc:
            page_text = page.get_text("text") or ""
            if page_text.strip():
                chunks.append(page_text)
            # Also flatten tables if PyMuPDF detects them for better label:value pairing
            try:
                tables = page.find_tables()
                for tbl in tables.tables:
                    for row in tbl.extract():
                        cleaned = [str(c).replace("\n", " ").strip() for c in row if c]
                        if len(cleaned) >= 2:
                            chunks.append(" : ".join(cleaned))
            except Exception:
                # Table detection is optional; never fail extraction because of it
                pass
    return "\n".join(chunks)


def _extract_labeled_gstin(text: str, label_re: str) -> Optional[str]:
    pat = re.compile(rf"(?i){label_re}[^\n]{{0,180}}?([0-9]{{2}}[A-Z]{{5}}[0-9]{{4}}[A-Z][1-9A-Z]Z[0-9A-Z])", re.DOTALL)
    match = pat.search(text.upper())
    return match.group(1) if match else None


def parse_invoice_text(text: str, method: str = "PYMUPDF", initial_notes: Optional[list[str]] = None) -> ExtractedInvoiceData:
    """Parse normalized invoice fields from raw extracted text without fabricating data."""
    result = ExtractedInvoiceData(
        extraction_method=method,
        extraction_notes=list(initial_notes or []),
        raw_text=text[:50000],
    )

    if not text or len(re.sub(r"\W+", "", text)) < 15:
        result.extraction_status = "NEEDS_MANUAL_REVIEW"
        result.extraction_notes.append("Insufficient readable text found in document.")
        return result

    result.invoice_number = extract_invoice_number(text)

    for pat in INVOICE_DATE_PATTERNS:
        m = pat.search(text)
        if m:
            parsed = parse_date_string(m.group(1))
            if parsed:
                result.invoice_date = parsed
                break

    for pat in DUE_DATE_PATTERNS:
        m = pat.search(text)
        if m:
            parsed = parse_date_string(m.group(1))
            if parsed:
                result.due_date = parsed
                break

    # Party names
    result.seller_name = extract_party_name(text, SELLER_LABEL_PATTERNS)
    result.buyer_name = extract_party_name(text, BUYER_LABEL_PATTERNS)

    # Fallback seller name from top non-generic header line
    if not result.seller_name:
        for line in text.splitlines()[:6]:
            s = line.strip()
            if (
                3 <= len(s) <= 80
                and not re.match(r"(?i)^(tax\s+invoice|invoice|original|duplicate|gst|bill\s+of\s+supply|page\s+\d)", s)
                and not re.search(r"(?i)(gstin|date|invoice\s*no)", s)
            ):
                result.seller_name = s
                break

    # GSTIN extraction (labeled first, then positional fallback)
    gstins = extract_gstins(text)
    seller_g = _extract_labeled_gstin(text, r"(?:SELLER|SUPPLIER|VENDOR|FROM|BILLED\s+BY)\s*")
    buyer_g = _extract_labeled_gstin(text, r"(?:BUYER|BILL\s+TO|BILLED\s+TO|CUSTOMER|RECIPIENT)\s*")
    if seller_g:
        result.seller_gstin = seller_g
    elif gstins:
        result.seller_gstin = gstins[0]
    if buyer_g:
        result.buyer_gstin = buyer_g
    elif len(gstins) >= 2:
        for g in gstins:
            if g != result.seller_gstin:
                result.buyer_gstin = g
                break

    for label, gval in (("Seller", result.seller_gstin), ("Buyer", result.buyer_gstin)):
        if gval and not validate_gstin_checksum(gval):
            result.extraction_notes.append(f"{label} GSTIN '{gval}' failed checksum verification.")

    # Monetary amounts
    taxable = extract_first_amount(TAXABLE_PATTERNS, text)
    cgst = extract_first_amount(CGST_PATTERNS, text)
    sgst = extract_first_amount(SGST_PATTERNS, text)
    igst = extract_first_amount(IGST_PATTERNS, text)
    total = extract_first_amount(TOTAL_PATTERNS, text)

    result.taxable_amount = to_decimal(taxable) if taxable is not None else ZERO
    result.cgst_amount = to_decimal(cgst) if cgst is not None else ZERO
    result.sgst_amount = to_decimal(sgst) if sgst is not None else ZERO
    result.igst_amount = to_decimal(igst) if igst is not None else ZERO
    result.total_amount = to_decimal(total) if total is not None else ZERO

    # Tax consistency check (do NOT invent total, only report or flag mismatch)
    tax_sum = result.taxable_amount + result.cgst_amount + result.sgst_amount + result.igst_amount
    if result.total_amount > ZERO and result.taxable_amount > ZERO:
        diff = abs(result.total_amount - tax_sum)
        if diff > Decimal("2.00"):
            result.extraction_notes.append(
                f"Tax arithmetic mismatch: taxable + GST ({tax_sum:.2f}) differs from total ({result.total_amount:.2f})."
            )
    elif result.total_amount == ZERO and tax_sum > ZERO:
        result.extraction_notes.append(
            f"Total amount label not found; computed taxable + taxes = {tax_sum:.2f}. Please verify manually."
        )

    # Compute confidence score (0 - 100)
    score = 0.0
    if result.invoice_number:
        score += 25.0
    else:
        result.extraction_notes.append("Invoice number could not be detected.")
    if result.invoice_date:
        score += 20.0
    else:
        result.extraction_notes.append("Invoice date could not be detected.")
    if result.total_amount > ZERO:
        score += 25.0
    else:
        result.extraction_notes.append("Total invoice amount could not be detected.")
    if result.seller_gstin or result.buyer_gstin:
        score += 15.0
    if result.seller_name or result.buyer_name:
        score += 10.0
    if result.taxable_amount > ZERO:
        score += 5.0

    # Reduce slightly if tax math mismatch or OCR
    if any("arithmetic mismatch" in n for n in result.extraction_notes):
        score = max(0.0, score - 15.0)
    if method == "OCR":
        score = max(0.0, score - 5.0)

    result.extraction_confidence = round(min(100.0, score), 1)

    has_core = bool(result.invoice_number and result.invoice_date and result.total_amount > ZERO)
    if has_core and result.extraction_confidence >= 70.0 and not any("arithmetic mismatch" in n for n in result.extraction_notes):
        result.extraction_status = "EXTRACTED"
    else:
        result.extraction_status = "NEEDS_MANUAL_REVIEW"

    return result


def extract_invoice_from_pdf(pdf_path: Path, run_ocr: bool = True) -> ExtractedInvoiceData:
    """Full PDF extraction pipeline: embedded text -> OCR fallback -> field parsing."""
    notes: list[str] = []
    method = "PYMUPDF"
    text = ""

    try:
        text = _extract_embedded_text(pdf_path)
    except Exception as exc:
        logger.exception("PyMuPDF failed reading %s", pdf_path.name)
        return ExtractedInvoiceData(
            extraction_status="FAILED",
            extraction_method="PYMUPDF",
            extraction_confidence=0.0,
            extraction_notes=[f"Could not read PDF file: {exc}"],
        )

    alnum_count = len(re.sub(r"\W+", "", text))
    if alnum_count < MIN_EMBEDDED_ALNUM_CHARS:
        if run_ocr:
            ocr_text, ocr_notes = ocr_pdf_pages(pdf_path)
            notes.extend(ocr_notes)
            if ocr_text.strip():
                text = ocr_text
                method = "OCR"
            else:
                notes.append("Document appears to be scanned/image-only and no OCR text was extracted.")
        else:
            notes.append("Document appears to be scanned/image-only; OCR is disabled in settings.")

    return parse_invoice_text(text, method=method, initial_notes=notes)
