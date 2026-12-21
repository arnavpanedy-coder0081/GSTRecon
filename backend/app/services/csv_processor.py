"""Configurable Pandas-based bank statement CSV processor."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from app.core.money import ZERO, to_decimal
from app.extraction.patterns import parse_date_string
from app.schemas.dto import ColumnMapping

CANDIDATE_ENCODINGS = ("utf-8-sig", "utf-8", "utf-16", "cp1252", "latin-1")
CANDIDATE_DELIMITERS = (",", ";", "\t", "|")

DATE_HEADERS = ("txn date", "transaction date", "value date", "posting date", "trans date", "date")
DESC_HEADERS = ("description", "narration", "particulars", "transaction details", "details", "remarks", "memo", "payee")
REF_HEADERS = ("chq/ref no", "ref no", "reference", "utr", "cheque no", "chq no", "ref", "transaction id", "txn id", "doc no")
DEBIT_HEADERS = ("debit", "withdrawal", "withdrawal amt", "dr amount", "dr", "debit amount", "paid out", "amount debited")
CREDIT_HEADERS = ("credit", "deposit", "deposit amt", "cr amount", "cr", "credit amount", "paid in", "amount credited")
AMOUNT_HEADERS = ("amount", "txn amount", "transaction amount", "value")
TYPE_HEADERS = ("type", "dr/cr", "cr/dr", "debit/credit", "indicator", "txn type")
BALANCE_HEADERS = ("balance", "closing balance", "running balance", "available balance", "bal")


def detect_encoding(raw_bytes: bytes) -> str:
    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    for enc in CANDIDATE_ENCODINGS:
        if enc == "utf-16":
            continue
        try:
            raw_bytes[:65536].decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"


def detect_delimiter(sample_text: str) -> str:
    try:
        dialect = csv.Sniffer().sniff(sample_text[:8192], delimiters="".join(CANDIDATE_DELIMITERS))
        if dialect.delimiter in CANDIDATE_DELIMITERS:
            return dialect.delimiter
    except csv.Error:
        pass
    counts = {d: sample_text[:4096].count(d) for d in CANDIDATE_DELIMITERS}
    best = max(counts, key=lambda k: counts[k])
    return best if counts[best] > 0 else ","


def _find_header_row_index(text: str, delimiter: str) -> int:
    """Skip bank banner/metadata rows above the actual CSV header row."""
    lines = text.splitlines()[:30]
    best_idx = 0
    best_score = -1
    for idx, line in enumerate(lines):
        if not line.strip():
            continue
        cols = [c.strip().lower() for c in next(csv.reader([line], delimiter=delimiter), [])]
        if len(cols) < 2:
            continue
        score = 0
        for col in cols:
            if any(h in col for h in DATE_HEADERS):
                score += 3
            if any(h in col for h in DESC_HEADERS):
                score += 3
            if any(h in col for h in DEBIT_HEADERS) or any(h in col for h in CREDIT_HEADERS) or any(h in col for h in AMOUNT_HEADERS):
                score += 2
            if any(h in col for h in REF_HEADERS):
                score += 1
            if any(h in col for h in BALANCE_HEADERS):
                score += 1
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx if best_score >= 4 else 0


def read_statement_dataframe(csv_path: Path) -> tuple[pd.DataFrame, str, str]:
    """Load CSV robustly handling encoding, delimiter, and bank metadata preamble rows."""
    raw = csv_path.read_bytes()
    encoding = detect_encoding(raw)
    text = raw.decode(encoding, errors="replace")
    delimiter = detect_delimiter(text)
    header_idx = _find_header_row_index(text, delimiter)

    df = pd.read_csv(
        io.StringIO(text),
        sep=delimiter,
        skiprows=header_idx,
        dtype=str,
        keep_default_na=False,
        on_bad_lines="skip",
    )
    # Strip whitespace and BOM from column names, drop completely empty unnamed columns
    df.columns = [re.sub(r"\s+", " ", str(c).replace("\ufeff", "").strip()) for c in df.columns]
    valid_cols = [
        c for c in df.columns
        if c and not (c.lower().startswith("unnamed:") and (df[c].str.strip() == "").all())
    ]
    df = df[valid_cols].copy()
    # Drop fully blank rows
    mask_nonempty = df.apply(lambda row: any(str(v).strip() != "" for v in row), axis=1)
    df = df[mask_nonempty].reset_index(drop=True)
    return df, delimiter, encoding


def _match_column(columns: list[str], keywords: tuple[str, ...], exclude: set[str] | None = None) -> Optional[str]:
    excl = exclude or set()
    normalized = [(c, re.sub(r"[^a-z0-9/ ]+", " ", c.lower()).strip()) for c in columns if c not in excl]
    # Exact match first
    for kw in keywords:
        for orig, norm in normalized:
            if norm == kw:
                return orig
    # Substring match
    for kw in keywords:
        for orig, norm in normalized:
            if kw in norm:
                return orig
    return None


def suggest_column_mapping(columns: list[str]) -> dict[str, Optional[str]]:
    used: set[str] = set()
    date_col = _match_column(columns, DATE_HEADERS, used)
    if date_col:
        used.add(date_col)
    desc_col = _match_column(columns, DESC_HEADERS, used)
    if desc_col:
        used.add(desc_col)
    ref_col = _match_column(columns, REF_HEADERS, used)
    if ref_col:
        used.add(ref_col)
    debit_col = _match_column(columns, DEBIT_HEADERS, used)
    if debit_col:
        used.add(debit_col)
    credit_col = _match_column(columns, CREDIT_HEADERS, used)
    if credit_col:
        used.add(credit_col)
    bal_col = _match_column(columns, BALANCE_HEADERS, used)
    if bal_col:
        used.add(bal_col)
    amount_col = None
    type_col = None
    if not debit_col and not credit_col:
        amount_col = _match_column(columns, AMOUNT_HEADERS, used)
        if amount_col:
            used.add(amount_col)
        type_col = _match_column(columns, TYPE_HEADERS, used)
        if type_col:
            used.add(type_col)

    return {
        "transaction_date": date_col,
        "description": desc_col,
        "reference_number": ref_col,
        "debit_amount": debit_col,
        "credit_amount": credit_col,
        "amount": amount_col,
        "type_column": type_col,
        "balance": bal_col,
        "date_format": None,
    }


def compute_transaction_hash(
    business_id: int,
    txn_date: date,
    description: str,
    reference_number: Optional[str],
    debit: Decimal,
    credit: Decimal,
    balance: Optional[Decimal] = None,
) -> str:
    norm_desc = re.sub(r"\s+", " ", (description or "").strip().upper())
    norm_ref = re.sub(r"\s+", "", (reference_number or "").strip().upper())
    bal_str = f"{balance:.2f}" if balance is not None else ""
    payload = f"{business_id}|{txn_date.isoformat()}|{norm_desc}|{norm_ref}|{debit:.2f}|{credit:.2f}|{bal_str}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _parse_date(raw: str, preferred_format: Optional[str] = None) -> Optional[date]:
    s = (raw or "").strip()
    if not s:
        return None
    if preferred_format:
        try:
            return datetime.strptime(s, preferred_format).date()
        except ValueError:
            pass
    # Strip trailing time component if present (e.g. "2026-04-01 12:30:00")
    s_date = re.split(r"[T\s](?=\d{2}:\d{2})", s)[0].strip()
    return parse_date_string(s_date)


@dataclass
class ParsedTransactionRow:
    transaction_date: date
    description: str
    reference_number: Optional[str]
    debit_amount: Decimal
    credit_amount: Decimal
    balance: Optional[Decimal]
    transaction_hash: str


@dataclass
class CSVParseResult:
    delimiter: str
    encoding: str
    total_rows: int
    valid_rows: list[ParsedTransactionRow] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)


def parse_statement_with_mapping(
    csv_path: Path,
    business_id: int,
    mapping: ColumnMapping,
) -> CSVParseResult:
    """Parse and validate every row of a CSV bank statement using the provided column mapping."""
    df, delimiter, encoding = read_statement_dataframe(csv_path)

    # Verify required mapped columns exist
    missing = [
        col for col in (
            mapping.transaction_date,
            mapping.description,
            mapping.reference_number,
            mapping.debit_amount,
            mapping.credit_amount,
            mapping.amount,
            mapping.type_column,
            mapping.balance,
        )
        if col and col not in df.columns
    ]
    if missing:
        raise ValueError(f"Mapped columns not found in CSV: {', '.join(missing)}")

    if not mapping.debit_amount and not mapping.credit_amount and not mapping.amount:
        raise ValueError("Provide either debit/credit columns or a single amount column.")

    result = CSVParseResult(delimiter=delimiter, encoding=encoding, total_rows=len(df))

    for idx, row in df.iterrows():
        row_num = int(idx) + 2  # approximate 1-indexed spreadsheet row
        raw_date = str(row.get(mapping.transaction_date, "")).strip()
        raw_desc = str(row.get(mapping.description, "")).strip()

        # Skip summary footer rows like "Total" or "Opening Balance" with invalid date
        parsed_date = _parse_date(raw_date, mapping.date_format)
        if parsed_date is None:
            result.errors.append({"row": row_num, "error": f"Invalid or missing date: '{raw_date}'"})
            continue

        if not raw_desc:
            result.errors.append({"row": row_num, "error": "Transaction description is empty."})
            continue

        ref_val = str(row.get(mapping.reference_number, "")).strip() if mapping.reference_number else ""
        ref_clean = ref_val or None

        debit = ZERO
        credit = ZERO
        if mapping.amount:
            raw_amt = str(row.get(mapping.amount, "")).strip()
            amt = to_decimal(raw_amt)
            raw_type = str(row.get(mapping.type_column, "")).strip().upper() if mapping.type_column else ""
            if raw_amt.upper().endswith("DR") or raw_type in ("DR", "DEBIT", "D", "WITHDRAWAL", "W"):
                debit = abs(amt)
            elif raw_amt.upper().endswith("CR") or raw_type in ("CR", "CREDIT", "C", "DEPOSIT"):
                credit = abs(amt)
            elif amt < ZERO:
                debit = abs(amt)
            else:
                credit = amt
        else:
            if mapping.debit_amount:
                debit = abs(to_decimal(row.get(mapping.debit_amount, "")))
            if mapping.credit_amount:
                credit = abs(to_decimal(row.get(mapping.credit_amount, "")))

        if debit == ZERO and credit == ZERO:
            result.errors.append({"row": row_num, "error": "Both debit and credit amounts are zero or invalid."})
            continue

        bal: Optional[Decimal] = None
        if mapping.balance:
            raw_bal = str(row.get(mapping.balance, "")).strip()
            if raw_bal:
                bal = to_decimal(raw_bal)

        tx_hash = compute_transaction_hash(
            business_id=business_id,
            txn_date=parsed_date,
            description=raw_desc,
            reference_number=ref_clean,
            debit=debit,
            credit=credit,
            balance=bal,
        )

        result.valid_rows.append(
            ParsedTransactionRow(
                transaction_date=parsed_date,
                description=raw_desc[:1000],
                reference_number=ref_clean[:160] if ref_clean else None,
                debit_amount=debit,
                credit_amount=credit,
                balance=bal,
                transaction_hash=tx_hash,
            )
        )

    return result
