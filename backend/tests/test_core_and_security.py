"""Unit tests for money calculations, security helpers, and log masking."""

from decimal import Decimal
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.core.logging_config import mask_sensitive
from app.core.money import format_inr, from_paise, to_decimal, to_paise
from app.core.security import (
    resolve_safe_path,
    sanitize_filename,
    validate_csv_bytes,
    validate_pdf_bytes,
    verify_token,
)


def test_to_decimal_indian_formats():
    assert to_decimal("₹1,23,456.78") == Decimal("123456.78")
    assert to_decimal("INR 45,000") == Decimal("45000.00")
    assert to_decimal("Rs. 999.5") == Decimal("999.50")
    assert to_decimal("(1,200.25)") == Decimal("-1200.25")
    assert to_decimal("2,500.00 Dr") == Decimal("2500.00")
    assert to_decimal("1.234,56") == Decimal("1234.56")
    assert to_decimal("-") == Decimal("0.00")
    assert to_decimal(None) == Decimal("0.00")


def test_paise_roundtrip_no_float_drift():
    # Classic float trap: 0.1 + 0.2
    p = to_paise("0.10") + to_paise("0.20")
    assert p == 30
    assert from_paise(p) == Decimal("0.30")
    assert format_inr("1234567.89") == "₹12,34,567.89"
    assert format_inr("-5000.50") == "-₹5,000.50"


def test_token_verification():
    assert verify_token(None, None) is True
    assert verify_token("abc", "abc") is True
    assert verify_token("wrong", "abc") is False
    assert verify_token(None, "abc") is False


def test_path_traversal_blocked(tmp_path: Path):
    base = tmp_path / "storage"
    base.mkdir()
    ok = resolve_safe_path(base, "sub/file.pdf")
    assert str(ok).startswith(str(base.resolve()))
    with pytest.raises(HTTPException):
        resolve_safe_path(base, "../../etc/passwd")


def test_filename_sanitization_and_validation():
    assert sanitize_filename("../../evil<script>.pdf") == "evil_script_.pdf"
    validate_pdf_bytes(b"%PDF-1.7\ncontent", 1024)
    with pytest.raises(HTTPException):
        validate_pdf_bytes(b"not a pdf", 1024)
    with pytest.raises(HTTPException):
        validate_pdf_bytes(b"%PDF-1.4\n" + b"x" * 200, 100)

    validate_csv_bytes(b"Date,Description,Credit\n01-04-2026,Test,100\n", "stmt.csv", 1024)
    with pytest.raises(HTTPException):
        validate_csv_bytes(b"abc", "malware.exe", 1024)
    with pytest.raises(HTTPException):
        validate_csv_bytes(b"abc\x00def", "fake.csv", 1024)


def test_sensitive_log_masking():
    raw = "gstin=27AABCU9603R1ZM email=finance@acme.in phone=9876543210 token=supersecret123"
    masked = mask_sensitive(raw)
    assert "9603" not in masked
    assert "finance@acme.in" not in masked
    assert "9876543210" not in masked
    assert "supersecret123" not in masked
