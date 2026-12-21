"""Extensible regex patterns and validators for Indian GST invoices."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from app.core.money import ZERO, to_decimal

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")

INVOICE_NUMBER_PATTERNS = [
    re.compile(r"(?i)\binvoice\s*(?:no\.?|number|#|id)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-_.]{1,35})"),
    re.compile(r"(?i)\binv\s*(?:no\.?|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-_.]{1,35})"),
    re.compile(r"(?i)\bbill\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-_.]{1,35})"),
    re.compile(r"(?i)\btax\s+invoice\s*(?:no\.?|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-_.]{1,35})"),
    re.compile(r"(?i)\bdocument\s*(?:no\.?|number)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-_.]{1,35})"),
]

# Date patterns covering DD-MM-YYYY, DD/MM/YYYY, YYYY-MM-DD, DD MMM YYYY
DATE_TOKEN = (
    r"(?:\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}"
    r"|\d{4}[/\-.]\d{1,2}[/\-.]\d{1,2}"
    r"|\d{1,2}[\s\-][A-Za-z]{3,9}[\s\-,]+\d{2,4})"
)

INVOICE_DATE_PATTERNS = [
    re.compile(rf"(?i)\binvoice\s*date\s*[:\-]?\s*({DATE_TOKEN})"),
    re.compile(rf"(?i)\bdated\s*[:\-]?\s*({DATE_TOKEN})"),
    re.compile(rf"(?i)\bdate\s+of\s+issue\s*[:\-]?\s*({DATE_TOKEN})"),
    re.compile(rf"(?i)\bbill\s*date\s*[:\-]?\s*({DATE_TOKEN})"),
    re.compile(rf"(?i)\bdate\s*[:\-]\s*({DATE_TOKEN})"),
]

DUE_DATE_PATTERNS = [
    re.compile(rf"(?i)\bdue\s*date\s*[:\-]?\s*({DATE_TOKEN})"),
    re.compile(rf"(?i)\bpayment\s*due\s*(?:by|on|date)?\s*[:\-]?\s*({DATE_TOKEN})"),
    re.compile(rf"(?i)\bpay\s*by\s*[:\-]?\s*({DATE_TOKEN})"),
]

AMT_TOKEN = r"(?:(?:INR|Rs\.?|₹)\s*)?(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"

TAXABLE_PATTERNS = [
    re.compile(rf"(?i)\btaxable\s*(?:amount|value|total)\s*[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\bsub[\s\-]*total\s*[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\bbasic\s*amount\s*[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\bnet\s*amount\s*(?:before\s*tax)?\s*[:\-]?\s*{AMT_TOKEN}"),
]

CGST_PATTERNS = [
    re.compile(rf"(?i)\bCGST\s*(?:@\s*\d+(?:\.\d+)?%?\s*)?(?:amount\s*)?[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\bcentral\s*(?:tax|gst)\s*(?:@\s*\d+(?:\.\d+)?%?\s*)?[:\-]?\s*{AMT_TOKEN}"),
]

SGST_PATTERNS = [
    re.compile(rf"(?i)\bSGST\s*(?:@\s*\d+(?:\.\d+)?%?\s*)?(?:amount\s*)?[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\bstate\s*(?:tax|gst)\s*(?:@\s*\d+(?:\.\d+)?%?\s*)?[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\bUTGST\s*(?:@\s*\d+(?:\.\d+)?%?\s*)?[:\-]?\s*{AMT_TOKEN}"),
]

IGST_PATTERNS = [
    re.compile(rf"(?i)\bIGST\s*(?:@\s*\d+(?:\.\d+)?%?\s*)?(?:amount\s*)?[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\bintegrated\s*(?:tax|gst)\s*(?:@\s*\d+(?:\.\d+)?%?\s*)?[:\-]?\s*{AMT_TOKEN}"),
]

TOTAL_PATTERNS = [
    re.compile(rf"(?i)\bgrand\s*total\s*[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\binvoice\s*total\s*[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\btotal\s*invoice\s*(?:amount|value)\s*[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\btotal\s*amount\s*(?:payable|due)?\s*[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\bamount\s*payable\s*[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)\bnet\s*payable\s*[:\-]?\s*{AMT_TOKEN}"),
    re.compile(rf"(?i)^\s*total\s*[:\-]?\s*{AMT_TOKEN}", re.MULTILINE),
]

SELLER_LABEL_PATTERNS = [
    re.compile(r"(?i)\b(?:seller|supplier|vendor|from|billed\s+by|sold\s+by)\s*[:\-]\s*(.+)"),
]

BUYER_LABEL_PATTERNS = [
    re.compile(r"(?i)\b(?:buyer|bill\s+to|billed\s+to|customer|recipient|ship\s+to|to)\s*[:\-]\s*(.+)"),
]

IGNORE_INV_WORDS = {
    "DATE", "DATED", "TO", "FROM", "TAX", "GST", "GSTIN", "AMOUNT", "TOTAL",
    "NUMBER", "NO", "DETAILS", "COPY", "ORIGINAL", "DUPLICATE", "BILL", "INVOICE",
}


def validate_gstin_checksum(gstin: str) -> bool:
    """Validate Indian GSTIN format and mod-36 check digit."""
    if not gstin or len(gstin) != 15:
        return False
    gstin = gstin.upper()
    if not GSTIN_RE.fullmatch(gstin):
        return False
    factor = 1
    total = 0
    for ch in gstin[:14]:
        code_point = GSTIN_CHARS.find(ch)
        if code_point < 0:
            return False
        addend = factor * code_point
        factor = 2 if factor == 1 else 1
        addend = (addend // 36) + (addend % 36)
        total += addend
    check_code_point = (36 - (total % 36)) % 36
    return gstin[14] == GSTIN_CHARS[check_code_point]


def parse_date_string(raw: str | None) -> Optional[date]:
    if not raw:
        return None
    cleaned = re.sub(r"\s+", " ", raw.strip()).replace(",", "")
    formats = [
        "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
        "%d-%m-%y", "%d/%m/%y", "%d.%m.%y",
        "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d",
        "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%B-%Y",
        "%d %b %y", "%d-%b-%y",
        "%b %d %Y", "%B %d %Y",
        "%m/%d/%Y", "%m-%d-%Y",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(cleaned, fmt).date()
            if 1990 <= dt.year <= 2100:
                return dt
        except ValueError:
            continue
    return None


def extract_first_amount(patterns: list[re.Pattern[str]], text: str) -> Optional[Decimal]:
    for pat in patterns:
        match = pat.search(text)
        if match:
            val = to_decimal(match.group(1), default=Decimal("-1.00"))
            if val >= ZERO:
                return val
    return None


def extract_invoice_number(text: str) -> Optional[str]:
    for pat in INVOICE_NUMBER_PATTERNS:
        for match in pat.finditer(text):
            candidate = match.group(1).strip().strip(".,;:")
            if len(candidate) < 2:
                continue
            if candidate.upper() in IGNORE_INV_WORDS:
                continue
            # Prefer tokens containing at least one digit
            if re.search(r"\d", candidate):
                return candidate
    return None


def extract_party_name(text: str, patterns: list[re.Pattern[str]]) -> Optional[str]:
    lines = text.splitlines()
    for pat in patterns:
        for idx, line in enumerate(lines):
            match = pat.search(line)
            if match:
                value = match.group(1).strip(" :-,\t")
                # Discard header echoes like "GSTIN" or bare labels
                if value and not re.match(r"(?i)^(gstin|address|phone|email|date|invoice|pan)\b", value):
                    if len(value) >= 2:
                        return value[:255]
                if idx + 1 < len(lines):
                    nxt = lines[idx + 1].strip(" :-,\t")
                    if nxt and len(nxt) >= 2 and not re.match(r"(?i)^(gstin|address|phone|email)\b", nxt):
                        return nxt[:255]
    return None


def extract_gstins(text: str) -> list[str]:
    upper = text.upper()
    seen: list[str] = []
    for match in GSTIN_RE.finditer(upper):
        code = match.group(1)
        if code not in seen:
            seen.append(code)
    return seen
