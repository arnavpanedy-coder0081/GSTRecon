"""Text normalization helpers for GST reconciliation matching."""

from __future__ import annotations

import re

COMPANY_STOP_WORDS = {
    "PVT", "PRIVATE", "LTD", "LIMITED", "LLP", "INC", "CORP", "CORPORATION",
    "CO", "COMPANY", "ENTERPRISES", "ENTERPRISE", "SOLUTIONS", "SERVICES",
    "INDIA", "IND", "TRADING", "TRADERS", "TECHNOLOGIES", "TECH", "THE", "AND",
    "M/S", "MS", "SHRI", "SRI", "ASSOCIATES", "HOLDINGS", "GROUP", "OPC",
}

ALNUM_ONLY_RE = re.compile(r"[^A-Z0-9]")
TOKEN_SPLIT_RE = re.compile(r"[^A-Z0-9]+")
INV_PREFIX_RE = re.compile(r"^(?:INV|INVOICE|BILL|TAX|GST|DOC|REF)[\s\-_/]*")


def normalize_invoice_number(raw: str | None) -> str:
    """Normalize an invoice number for exact and fuzzy comparison."""
    if not raw:
        return ""
    s = raw.strip().upper()
    s = re.sub(r"[^A-Z0-9]", "", s)
    return s


def strip_invoice_prefix(raw: str | None) -> str:
    """Return invoice core identifier without common prefix/separators."""
    if not raw:
        return ""
    s = raw.strip().upper()
    s = INV_PREFIX_RE.sub("", s)
    s = ALNUM_ONLY_RE.sub("", s)
    return s.lstrip("0") or s


def normalize_reference(raw: str | None) -> str:
    if not raw:
        return ""
    return ALNUM_ONLY_RE.sub("", raw.strip().upper())


def normalize_business_name(raw: str | None) -> str:
    """Normalize business names removing legal suffixes and punctuation."""
    if not raw:
        return ""
    tokens = [t for t in TOKEN_SPLIT_RE.split(raw.upper()) if t]
    filtered = [t for t in tokens if t not in COMPANY_STOP_WORDS]
    result = " ".join(filtered if filtered else tokens)
    return result.strip()


def normalize_gstin(raw: str | None) -> str:
    if not raw:
        return ""
    return ALNUM_ONLY_RE.sub("", raw.strip().upper())


def tokenize_narration(text: str | None) -> list[str]:
    if not text:
        return []
    return [t for t in TOKEN_SPLIT_RE.split(text.upper()) if len(t) >= 2]
