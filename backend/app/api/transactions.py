"""Bank transaction query endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.money import ZERO, to_decimal
from app.database.session import get_db
from app.models.entities import Transaction
from app.reconciliation.engine import get_allocated_by_transaction
from app.schemas.dto import TransactionOut

router = APIRouter(prefix="/transactions", tags=["Transactions"])


def _serialize_txn(t: Transaction, allocated) -> TransactionOut:
    credit = to_decimal(t.credit_amount)
    avail = max(ZERO, credit - allocated)
    return TransactionOut(
        id=t.id,
        business_id=t.business_id,
        statement_id=t.statement_id,
        transaction_date=t.transaction_date,
        description=t.description,
        reference_number=t.reference_number,
        debit_amount=to_decimal(t.debit_amount),
        credit_amount=credit,
        balance=to_decimal(t.balance) if t.balance is not None else None,
        transaction_hash=t.transaction_hash,
        is_duplicate=t.is_duplicate,
        reconciliation_status=t.reconciliation_status,
        allocated_amount=allocated,
        available_credit=avail,
        created_at=t.created_at,
    )


@router.get("", response_model=list[TransactionOut])
def list_transactions(
    business_id: int = Query(...),
    statement_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    txn_type: Optional[str] = Query(default=None, alias="type"),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=500, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    q = db.query(Transaction).filter(Transaction.business_id == business_id)
    if statement_id is not None:
        q = q.filter(Transaction.statement_id == statement_id)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Transaction.description.ilike(like),
                Transaction.reference_number.ilike(like),
            )
        )
    if txn_type == "CREDIT":
        q = q.filter(Transaction.credit_amount > 0)
    elif txn_type == "DEBIT":
        q = q.filter(Transaction.debit_amount > 0)
    if status_filter and status_filter != "ALL":
        q = q.filter(Transaction.reconciliation_status == status_filter)

    txns = (
        q.order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    alloc_map = get_allocated_by_transaction(db, business_id, approved_only=True)
    return [_serialize_txn(t, alloc_map.get(t.id, ZERO)) for t in txns]


@router.get("/{transaction_id}", response_model=TransactionOut)
def get_transaction(transaction_id: int, db: Session = Depends(get_db)):
    t = db.query(Transaction).filter(Transaction.id == transaction_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    alloc_map = get_allocated_by_transaction(db, t.business_id, approved_only=True)
    return _serialize_txn(t, alloc_map.get(t.id, ZERO))
