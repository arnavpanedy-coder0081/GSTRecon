"""Pydantic v2 request and response schemas for GSTRecon API."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Optional

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

MoneyOut = Annotated[Decimal, PlainSerializer(lambda v: f"{Decimal(v):.2f}", return_type=str, when_used="json")]

GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def normalize_gstin(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().upper().replace(" ", "")
    return cleaned or None


def validate_gstin_format(value: str | None) -> str | None:
    cleaned = normalize_gstin(value)
    if cleaned is None:
        return None
    if not GSTIN_PATTERN.match(cleaned):
        raise ValueError("GSTIN must be a valid 15-character Indian GST Identification Number.")
    return cleaned


# --- Businesses ---

class BusinessCreate(BaseModel):
    business_name: str = Field(..., min_length=1, max_length=255)
    gstin: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=40)
    address: Optional[str] = Field(None, max_length=1000)

    @field_validator("business_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Business name cannot be blank.")
        return s

    @field_validator("gstin")
    @classmethod
    def check_gstin(cls, v: str | None) -> str | None:
        return validate_gstin_format(v)


class BusinessUpdate(BaseModel):
    business_name: Optional[str] = Field(None, min_length=1, max_length=255)
    gstin: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=40)
    address: Optional[str] = Field(None, max_length=1000)

    @field_validator("gstin")
    @classmethod
    def check_gstin(cls, v: str | None) -> str | None:
        return validate_gstin_format(v)


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_name: str
    gstin: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    address: Optional[str]
    created_at: datetime
    updated_at: datetime
    invoice_count: int = 0
    transaction_count: int = 0


# --- Invoices ---

class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    invoice_number: Optional[str]
    invoice_date: Optional[date]
    due_date: Optional[date]
    seller_name: Optional[str]
    buyer_name: Optional[str]
    seller_gstin: Optional[str]
    buyer_gstin: Optional[str]
    category: Optional[str]
    taxable_amount: MoneyOut
    cgst_amount: MoneyOut
    sgst_amount: MoneyOut
    igst_amount: MoneyOut
    total_amount: MoneyOut
    extraction_status: str
    extraction_method: Optional[str]
    extraction_confidence: float
    extraction_notes: Optional[str]
    original_filename: str
    file_hash: str
    is_duplicate_number: bool
    reconciliation_status: str
    manually_edited: bool
    allocated_amount: MoneyOut = Decimal("0.00")
    remaining_amount: MoneyOut = Decimal("0.00")
    created_at: datetime
    updated_at: datetime


class InvoiceUpdate(BaseModel):
    invoice_number: Optional[str] = Field(None, max_length=120)
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    seller_name: Optional[str] = Field(None, max_length=255)
    buyer_name: Optional[str] = Field(None, max_length=255)
    seller_gstin: Optional[str] = Field(None, max_length=20)
    buyer_gstin: Optional[str] = Field(None, max_length=20)
    category: Optional[str] = Field(None, max_length=80)
    taxable_amount: Optional[Decimal] = Field(None, ge=0)
    cgst_amount: Optional[Decimal] = Field(None, ge=0)
    sgst_amount: Optional[Decimal] = Field(None, ge=0)
    igst_amount: Optional[Decimal] = Field(None, ge=0)
    total_amount: Optional[Decimal] = Field(None, ge=0)
    extraction_status: Optional[str] = None
    extraction_notes: Optional[str] = None

    @field_validator("seller_gstin", "buyer_gstin")
    @classmethod
    def clean_gstin(cls, v: str | None) -> str | None:
        return normalize_gstin(v)


class InvoiceUploadItemResult(BaseModel):
    filename: str
    status: str
    invoice_id: Optional[int] = None
    message: str


class InvoiceUploadResponse(BaseModel):
    job_id: Optional[int] = None
    accepted: int
    duplicates: int
    errors: int
    items: list[InvoiceUploadItemResult]


# --- Bank Statements & Transactions ---

class ColumnMapping(BaseModel):
    transaction_date: str
    description: str
    reference_number: Optional[str] = None
    debit_amount: Optional[str] = None
    credit_amount: Optional[str] = None
    amount: Optional[str] = None
    type_column: Optional[str] = None
    balance: Optional[str] = None
    date_format: Optional[str] = None


class StatementPreviewResponse(BaseModel):
    statement_id: int
    detected_delimiter: str
    detected_encoding: str
    columns: list[str]
    suggested_mapping: dict[str, Optional[str]]
    sample_rows: list[dict[str, Any]]
    total_estimated_rows: int


class BankStatementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    bank_name: Optional[str]
    statement_name: str
    statement_period: Optional[str]
    file_hash: str
    detected_delimiter: Optional[str]
    detected_encoding: Optional[str]
    import_status: str
    total_rows: int
    imported_rows: int
    duplicate_rows: int
    invalid_rows: int
    validation_errors: list[dict[str, Any]] = Field(default_factory=list)
    imported_at: datetime


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    statement_id: int
    transaction_date: date
    description: str
    reference_number: Optional[str]
    debit_amount: MoneyOut
    credit_amount: MoneyOut
    balance: Optional[MoneyOut]
    transaction_hash: str
    is_duplicate: bool
    reconciliation_status: str
    allocated_amount: MoneyOut = Decimal("0.00")
    available_credit: MoneyOut = Decimal("0.00")
    created_at: datetime


# --- Reconciliation & Rules ---

class MatchingRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    business_id: int
    amount_tolerance: MoneyOut
    date_tolerance_days: int
    min_confidence_probable: float
    min_confidence_auto_approve: float
    auto_approve_exact: bool
    enable_partial_matching: bool
    enable_fuzzy_name: bool


class MatchingRuleUpdate(BaseModel):
    amount_tolerance: Optional[Decimal] = Field(None, ge=0, le=100000)
    date_tolerance_days: Optional[int] = Field(None, ge=0, le=365)
    min_confidence_probable: Optional[float] = Field(None, ge=0, le=100)
    min_confidence_auto_approve: Optional[float] = Field(None, ge=0, le=100)
    auto_approve_exact: Optional[bool] = None
    enable_partial_matching: Optional[bool] = None
    enable_fuzzy_name: Optional[bool] = None


class ReconciliationStartRequest(BaseModel):
    business_id: int
    clear_unreviewed: bool = True


class ManualMatchRequest(BaseModel):
    business_id: int
    invoice_id: int
    transaction_id: int
    matched_amount: Optional[Decimal] = Field(None, gt=0)
    notes: Optional[str] = Field(None, max_length=1000)


class MultiInvoiceAllocationItem(BaseModel):
    invoice_id: int
    amount: Decimal = Field(..., gt=0)


class MultiInvoiceAllocationRequest(BaseModel):
    business_id: int
    transaction_id: int
    allocations: list[MultiInvoiceAllocationItem] = Field(..., min_length=1)
    notes: Optional[str] = Field(None, max_length=1000)


class MatchDecisionRequest(BaseModel):
    notes: Optional[str] = Field(None, max_length=1000)


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    invoice_id: Optional[int]
    transaction_id: Optional[int]
    matched_amount: MoneyOut
    confidence_score: float
    matching_method: str
    match_status: str
    review_status: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    notes: Optional[str]
    invoice_number: Optional[str] = None
    invoice_date: Optional[date] = None
    invoice_total: Optional[MoneyOut] = None
    buyer_name: Optional[str] = None
    seller_name: Optional[str] = None
    transaction_date: Optional[date] = None
    transaction_description: Optional[str] = None
    transaction_reference: Optional[str] = None
    transaction_credit: Optional[MoneyOut] = None
    created_at: datetime
    updated_at: datetime


# --- Discrepancies ---

class DiscrepancyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    invoice_id: Optional[int]
    transaction_id: Optional[int]
    discrepancy_type: str
    expected_amount: MoneyOut
    actual_amount: MoneyOut
    difference_amount: MoneyOut
    description: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    resolution_status: str
    resolution_notes: Optional[str]
    invoice_number: Optional[str] = None
    transaction_reference: Optional[str] = None
    transaction_description: Optional[str] = None
    created_at: datetime
    resolved_at: Optional[datetime]


class DiscrepancyUpdate(BaseModel):
    resolution_status: Optional[str] = Field(None, pattern="^(OPEN|IN_REVIEW|RESOLVED|DISMISSED)$")
    resolution_notes: Optional[str] = Field(None, max_length=2000)


# --- Jobs ---

class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: Optional[int]
    job_type: str
    job_status: str
    progress: int
    total_items: int
    processed_items: int
    result: Optional[dict[str, Any]] = None
    error_message: Optional[str]
    cancel_requested: bool
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime


# --- Reports ---

class ReportExportRequest(BaseModel):
    business_id: int
    period_start: Optional[date] = None
    period_end: Optional[date] = None


class ReportRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    report_type: str
    filename: str
    period_start: Optional[date]
    period_end: Optional[date]
    created_at: datetime


# --- Settings & System ---

class SettingsUpdate(BaseModel):
    currency: Optional[str] = Field(None, max_length=10)
    date_format: Optional[str] = Field(None, max_length=20)
    theme: Optional[str] = Field(None, pattern="^(light|dark|system)$")
    privacy_mask_logs: Optional[bool] = None
    auto_run_ocr: Optional[bool] = None
    skip_duplicate_imports: Optional[bool] = None
    storage_location: Optional[str] = Field(None, max_length=500)


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: Optional[int]
    action: str
    entity_type: str
    entity_id: Optional[int]
    details: Optional[str]
    created_at: datetime
