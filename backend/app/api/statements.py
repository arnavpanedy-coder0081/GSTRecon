"""Bank statement CSV upload, column mapping preview, import, and delete endpoints."""

from __future__ import annotations

import json
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import resolve_safe_path, sanitize_filename, sha256_bytes, validate_csv_bytes
from app.database.session import get_db
from app.models.entities import BankStatement, Business, Transaction
from app.reconciliation.engine import refresh_reconciliation_statuses
from app.schemas.dto import BankStatementOut, ColumnMapping, StatementPreviewResponse
from app.services.audit_service import log_audit
from app.services.csv_processor import (
    parse_statement_with_mapping,
    read_statement_dataframe,
    suggest_column_mapping,
)

router = APIRouter(prefix="/statements", tags=["Bank Statements"])


def _serialize_statement(st: BankStatement) -> BankStatementOut:
    errors = []
    if st.validation_errors_json:
        try:
            errors = json.loads(st.validation_errors_json)
        except json.JSONDecodeError:
            errors = []
    return BankStatementOut(
        id=st.id,
        business_id=st.business_id,
        bank_name=st.bank_name,
        statement_name=st.statement_name,
        statement_period=st.statement_period,
        file_hash=st.file_hash,
        detected_delimiter=st.detected_delimiter,
        detected_encoding=st.detected_encoding,
        import_status=st.import_status,
        total_rows=st.total_rows,
        imported_rows=st.imported_rows,
        duplicate_rows=st.duplicate_rows,
        invalid_rows=st.invalid_rows,
        validation_errors=errors,
        imported_at=st.imported_at,
    )


@router.post("/upload", response_model=StatementPreviewResponse, status_code=status.HTTP_201_CREATED)
async def upload_statement(
    business_id: int = Form(...),
    bank_name: Optional[str] = Form(default=None),
    statement_period: Optional[str] = Form(default=None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found.")

    data = await file.read()
    validate_csv_bytes(data, file.filename, settings.max_csv_size_bytes)

    file_hash = sha256_bytes(data)
    existing = (
        db.query(BankStatement)
        .filter(BankStatement.business_id == business_id, BankStatement.file_hash == file_hash)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This exact bank statement CSV file has already been uploaded for this business.",
        )

    biz_dir = settings.statements_dir / f"biz_{business_id}"
    biz_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename(file.filename, default="statement.csv")
    stored_path = resolve_safe_path(biz_dir, f"{uuid.uuid4().hex}_{safe_name}")
    stored_path.write_bytes(data)

    try:
        df, delimiter, encoding = read_statement_dataframe(stored_path)
    except Exception as exc:
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Unable to parse CSV file: {exc}") from exc

    columns = list(df.columns)
    if not columns:
        stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="CSV file contains no readable columns.")

    suggested = suggest_column_mapping(columns)
    sample_rows = df.head(8).to_dict(orient="records")

    st = BankStatement(
        business_id=business_id,
        bank_name=(bank_name or "").strip() or None,
        statement_name=file.filename or safe_name,
        statement_period=(statement_period or "").strip() or None,
        file_path=str(stored_path),
        file_hash=file_hash,
        detected_delimiter=delimiter,
        detected_encoding=encoding,
        import_status="AWAITING_MAPPING",
        total_rows=len(df),
    )
    db.add(st)
    db.commit()
    db.refresh(st)

    return StatementPreviewResponse(
        statement_id=st.id,
        detected_delimiter=delimiter,
        detected_encoding=encoding,
        columns=columns,
        suggested_mapping=suggested,
        sample_rows=sample_rows,
        total_estimated_rows=len(df),
    )


@router.get("/{statement_id}/preview", response_model=StatementPreviewResponse)
def preview_statement(statement_id: int, db: Session = Depends(get_db)):
    st = db.query(BankStatement).filter(BankStatement.id == statement_id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Statement not found.")
    fp = resolve_safe_path(settings.statements_dir, st.file_path)
    df, delimiter, encoding = read_statement_dataframe(fp)
    columns = list(df.columns)
    return StatementPreviewResponse(
        statement_id=st.id,
        detected_delimiter=delimiter,
        detected_encoding=encoding,
        columns=columns,
        suggested_mapping=suggest_column_mapping(columns),
        sample_rows=df.head(8).to_dict(orient="records"),
        total_estimated_rows=len(df),
    )


@router.post("/{statement_id}/import", response_model=BankStatementOut)
def import_statement(
    statement_id: int,
    mapping: ColumnMapping,
    db: Session = Depends(get_db),
):
    st = db.query(BankStatement).filter(BankStatement.id == statement_id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Statement not found.")
    if st.import_status == "IMPORTED":
        raise HTTPException(status_code=409, detail="This bank statement has already been imported.")

    fp = resolve_safe_path(settings.statements_dir, st.file_path)
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Statement CSV file missing on disk.")

    try:
        parsed = parse_statement_with_mapping(fp, st.business_id, mapping)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Gather existing transaction hashes in this business for duplicate detection
    existing_hashes = {
        h for (h,) in db.query(Transaction.transaction_hash)
        .filter(Transaction.business_id == st.business_id)
        .all()
    }
    seen_in_file: set[str] = set()
    imported_count = 0
    duplicate_count = 0

    for row in parsed.valid_rows:
        is_dup = row.transaction_hash in existing_hashes or row.transaction_hash in seen_in_file
        if is_dup:
            duplicate_count += 1
        seen_in_file.add(row.transaction_hash)

        txn = Transaction(
            business_id=st.business_id,
            statement_id=st.id,
            transaction_date=row.transaction_date,
            description=row.description,
            reference_number=row.reference_number,
            debit_amount=row.debit_amount,
            credit_amount=row.credit_amount,
            balance=row.balance,
            transaction_hash=row.transaction_hash,
            is_duplicate=is_dup,
            reconciliation_status="DUPLICATE" if is_dup else ("DEBIT" if row.credit_amount <= 0 else "UNMAPPED"),
        )
        db.add(txn)
        imported_count += 1

    st.column_mapping_json = mapping.model_dump_json()
    st.import_status = "IMPORTED"
    st.total_rows = parsed.total_rows
    st.imported_rows = imported_count
    st.duplicate_rows = duplicate_count
    st.invalid_rows = len(parsed.errors)
    st.validation_errors_json = json.dumps(parsed.errors[:100])

    log_audit(
        db,
        business_id=st.business_id,
        action="STATEMENT_IMPORTED",
        entity_type="bank_statement",
        entity_id=st.id,
        details=f"Imported {imported_count} txns ({duplicate_count} duplicates, {len(parsed.errors)} invalid rows).",
    )
    db.commit()
    db.refresh(st)
    return _serialize_statement(st)


@router.get("", response_model=list[BankStatementOut])
def list_statements(business_id: int = Query(...), db: Session = Depends(get_db)):
    rows = (
        db.query(BankStatement)
        .filter(BankStatement.business_id == business_id)
        .order_by(BankStatement.imported_at.desc())
        .all()
    )
    return [_serialize_statement(r) for r in rows]


@router.get("/{statement_id}", response_model=BankStatementOut)
def get_statement(statement_id: int, db: Session = Depends(get_db)):
    st = db.query(BankStatement).filter(BankStatement.id == statement_id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Statement not found.")
    return _serialize_statement(st)


@router.delete("/{statement_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_statement(statement_id: int, db: Session = Depends(get_db)):
    st = db.query(BankStatement).filter(BankStatement.id == statement_id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Statement not found.")
    biz_id = st.business_id
    fp_str = st.file_path
    name = st.statement_name
    db.delete(st)
    db.flush()
    refresh_reconciliation_statuses(db, biz_id)
    log_audit(
        db,
        business_id=biz_id,
        action="STATEMENT_DELETED",
        entity_type="bank_statement",
        entity_id=statement_id,
        details=f"Deleted statement '{name}'",
    )
    db.commit()
    try:
        fp = resolve_safe_path(settings.statements_dir, fp_str)
        if fp.exists():
            fp.unlink()
    except Exception:
        pass
    return None
