"""Database models for GSTRecon."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, MoneyType


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    invoices: Mapped[list["Invoice"]] = relationship(back_populates="business", cascade="all, delete-orphan")
    statements: Mapped[list["BankStatement"]] = relationship(back_populates="business", cascade="all, delete-orphan")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="business", cascade="all, delete-orphan")
    matches: Mapped[list["ReconciliationMatch"]] = relationship(back_populates="business", cascade="all, delete-orphan")
    discrepancies: Mapped[list["Discrepancy"]] = relationship(back_populates="business", cascade="all, delete-orphan")
    jobs: Mapped[list["ReconciliationJob"]] = relationship(back_populates="business", cascade="all, delete-orphan")
    matching_rule: Mapped[Optional["MatchingRule"]] = relationship(
        back_populates="business", uselist=False, cascade="all, delete-orphan"
    )


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("business_id", "file_hash", name="uq_invoice_business_file_hash"),
        Index("ix_invoices_business_date", "business_id", "invoice_date"),
        Index("ix_invoices_business_number", "business_id", "invoice_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_number: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    invoice_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    seller_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    buyer_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    seller_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True)
    buyer_gstin: Mapped[Optional[str]] = mapped_column(String(15), nullable=True)
    category: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, default="Sales")
    taxable_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    cgst_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    sgst_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    igst_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    total_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    extraction_status: Mapped[str] = mapped_column(String(40), nullable=False, default="PENDING", index=True)
    extraction_method: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    extraction_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    extraction_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_duplicate_number: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reconciliation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="UNMATCHED", index=True)
    manually_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    business: Mapped["Business"] = relationship(back_populates="invoices")
    matches: Mapped[list["ReconciliationMatch"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")


class BankStatement(Base):
    __tablename__ = "bank_statements"
    __table_args__ = (
        UniqueConstraint("business_id", "file_hash", name="uq_statement_business_file_hash"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    bank_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    statement_name: Mapped[str] = mapped_column(String(255), nullable=False)
    statement_period: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    detected_delimiter: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    detected_encoding: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    column_mapping_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    import_status: Mapped[str] = mapped_column(String(40), nullable=False, default="UPLOADED")
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    imported_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invalid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_errors_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    business: Mapped["Business"] = relationship(back_populates="statements")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="statement", cascade="all, delete-orphan")


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_business_date", "business_id", "transaction_date"),
        Index("ix_transactions_business_hash", "business_id", "transaction_hash"),
        Index("ix_transactions_business_ref", "business_id", "reference_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    statement_id: Mapped[int] = mapped_column(ForeignKey("bank_statements.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    reference_number: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    debit_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    credit_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    balance: Mapped[Optional[Decimal]] = mapped_column(MoneyType, nullable=True)
    transaction_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reconciliation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="UNMAPPED", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    business: Mapped["Business"] = relationship(back_populates="transactions")
    statement: Mapped["BankStatement"] = relationship(back_populates="transactions")
    matches: Mapped[list["ReconciliationMatch"]] = relationship(back_populates="transaction", cascade="all, delete-orphan")


class ReconciliationMatch(Base):
    __tablename__ = "reconciliation_matches"
    __table_args__ = (
        Index("ix_matches_business_status", "business_id", "match_status", "review_status"),
        Index("ix_matches_invoice", "invoice_id"),
        Index("ix_matches_transaction", "transaction_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id: Mapped[Optional[int]] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=True)
    transaction_id: Mapped[Optional[int]] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), nullable=True)
    matched_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    matching_method: Mapped[str] = mapped_column(String(60), nullable=False, default="AUTO")
    match_status: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    review_status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING", index=True)
    evidence_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    business: Mapped["Business"] = relationship(back_populates="matches")
    invoice: Mapped[Optional["Invoice"]] = relationship(back_populates="matches")
    transaction: Mapped[Optional["Transaction"]] = relationship(back_populates="matches")


class ReconciliationJob(Base):
    __tablename__ = "reconciliation_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[Optional[int]] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    job_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    job_status: Mapped[str] = mapped_column(String(30), nullable=False, default="QUEUED", index=True)
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    result_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    business: Mapped[Optional["Business"]] = relationship(back_populates="jobs")


class Discrepancy(Base):
    __tablename__ = "discrepancies"
    __table_args__ = (
        Index("ix_discrepancies_business_type", "business_id", "discrepancy_type", "resolution_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id: Mapped[Optional[int]] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True)
    transaction_id: Mapped[Optional[int]] = mapped_column(ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True)
    discrepancy_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    expected_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    actual_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    difference_amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("0.00"))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolution_status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN", index=True)
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    business: Mapped["Business"] = relationship(back_populates="discrepancies")


class MatchingRule(Base):
    __tablename__ = "matching_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), unique=True, nullable=False)
    amount_tolerance: Mapped[Decimal] = mapped_column(MoneyType, nullable=False, default=Decimal("1.00"))
    date_tolerance_days: Mapped[int] = mapped_column(Integer, nullable=False, default=45)
    min_confidence_probable: Mapped[float] = mapped_column(Float, nullable=False, default=65.0)
    min_confidence_auto_approve: Mapped[float] = mapped_column(Float, nullable=False, default=95.0)
    auto_approve_exact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    enable_partial_matching: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    enable_fuzzy_name: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    business: Mapped["Business"] = relationship(back_populates="matching_rule")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ReportRecord(Base):
    __tablename__ = "report_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    report_type: Mapped[str] = mapped_column(String(20), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    period_start: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    period_end: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SchemaVersion(Base):
    __tablename__ = "schema_migrations"

    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
