"""Exact Decimal monetary utilities for Indian GST accounting."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")


def to_decimal(value: Any, default: Decimal = ZERO) -> Decimal:
    """Safely convert numeric or formatted currency strings into Decimal(2)."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, Decimal):
        if value.is_nan() or value.is_infinite():
            return default
        return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    if isinstance(value, int):
        return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return default
        return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    raw = str(value).strip()
    if not raw or raw.lower() in {"-", "--", "n/a", "na", "nil", "none", "null", "nan"}:
        return default

    # Detect accounting parentheses negative: (1,234.50) -> -1234.50
    negative = False
    if raw.startswith("(") and raw.endswith(")"):
        negative = True
        raw = raw[1:-1].strip()

    # Handle explicit Dr/Cr suffixes commonly used in Indian bank statements
    upper = raw.upper()
    if upper.endswith("DR") or upper.endswith("CR"):
        raw = raw[:-2].strip()

    # Strip currency symbols, INR/Rs prefixes, whitespace
    raw = re.sub(r"(?i)(INR|RS\.?|₹|\$|€|£)", "", raw).strip()
    raw = raw.replace(" ", "").replace("\u00a0", "")

    if raw.startswith("+"):
        raw = raw[1:]
    elif raw.startswith("-"):
        negative = True
        raw = raw[1:]

    # Handle European decimal comma vs Indian/US thousands comma
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            # e.g. 1.234,56
            raw = raw.replace(".", "").replace(",", ".")
        else:
            # e.g. 1,23,456.78
            raw = raw.replace(",", "")
    elif "," in raw:
        parts = raw.split(",")
        if len(parts) == 2 and len(parts[1]) == 2 and parts[0].isdigit() and parts[1].isdigit():
            # e.g. 1234,50
            raw = raw.replace(",", ".")
        else:
            raw = raw.replace(",", "")

    raw = re.sub(r"[^0-9.]", "", raw)
    if not raw or raw == ".":
        return default
    # Guard against malformed multiple dots
    if raw.count(".") > 1:
        parts = raw.split(".")
        raw = "".join(parts[:-1]) + "." + parts[-1]

    try:
        dec = Decimal(raw).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        return -dec if negative else dec
    except InvalidOperation:
        return default


def to_paise(value: Any) -> int:
    """Convert a monetary value into integer minor units (paise)."""
    return int((to_decimal(value) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def from_paise(paise: int | None) -> Decimal:
    """Convert integer minor units (paise) back to Decimal rupees."""
    if paise is None:
        return ZERO
    return (Decimal(paise) / Decimal(100)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def format_inr(value: Any, include_symbol: bool = True) -> str:
    """Format a monetary amount using Indian numbering (e.g. ₹1,23,456.78)."""
    amount = to_decimal(value)
    negative = amount < 0
    abs_amount = abs(amount)
    int_part, frac_part = f"{abs_amount:.2f}".split(".")

    if len(int_part) > 3:
        last_three = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        formatted_int = ",".join(groups) + "," + last_three
    else:
        formatted_int = int_part

    prefix = "-" if negative else ""
    symbol = "₹" if include_symbol else ""
    return f"{prefix}{symbol}{formatted_int}.{frac_part}"
