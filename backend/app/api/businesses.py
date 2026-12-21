"""Business profile CRUD endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import Business, Invoice, MatchingRule, Transaction
from app.schemas.dto import BusinessCreate, BusinessOut, BusinessUpdate
from app.services.audit_service import log_audit

router = APIRouter(prefix="/businesses", tags=["Businesses"])


def _serialize_business(db: Session, biz: Business) -> BusinessOut:
    inv_count = db.query(func.count(Invoice.id)).filter(Invoice.business_id == biz.id).scalar() or 0
    txn_count = db.query(func.count(Transaction.id)).filter(Transaction.business_id == biz.id).scalar() or 0
    return BusinessOut(
        id=biz.id,
        business_name=biz.business_name,
        gstin=biz.gstin,
        email=biz.email,
        phone=biz.phone,
        address=biz.address,
        created_at=biz.created_at,
        updated_at=biz.updated_at,
        invoice_count=int(inv_count),
        transaction_count=int(txn_count),
    )


@router.post("", response_model=BusinessOut, status_code=status.HTTP_201_CREATED)
def create_business(payload: BusinessCreate, db: Session = Depends(get_db)):
    biz = Business(
        business_name=payload.business_name,
        gstin=payload.gstin,
        email=payload.email,
        phone=payload.phone,
        address=payload.address,
    )
    db.add(biz)
    db.flush()
    db.add(MatchingRule(business_id=biz.id))
    log_audit(
        db,
        business_id=biz.id,
        action="BUSINESS_CREATED",
        entity_type="business",
        entity_id=biz.id,
        details=f"Created business '{biz.business_name}'",
    )
    db.commit()
    db.refresh(biz)
    return _serialize_business(db, biz)


@router.get("", response_model=list[BusinessOut])
def list_businesses(db: Session = Depends(get_db)):
    businesses = db.query(Business).order_by(Business.created_at.desc()).all()
    return [_serialize_business(db, b) for b in businesses]


@router.get("/{business_id}", response_model=BusinessOut)
def get_business(business_id: int, db: Session = Depends(get_db)):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found.")
    return _serialize_business(db, biz)


@router.put("/{business_id}", response_model=BusinessOut)
def update_business(business_id: int, payload: BusinessUpdate, db: Session = Depends(get_db)):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found.")

    update_data = payload.model_dump(exclude_unset=True)
    for k, v in update_data.items():
        setattr(biz, k, v)

    log_audit(
        db,
        business_id=biz.id,
        action="BUSINESS_UPDATED",
        entity_type="business",
        entity_id=biz.id,
        details=f"Updated fields: {', '.join(sorted(update_data.keys()))}",
    )
    db.commit()
    db.refresh(biz)
    return _serialize_business(db, biz)


@router.delete("/{business_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_business(business_id: int, db: Session = Depends(get_db)):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Business not found.")
    name = biz.business_name
    db.delete(biz)
    log_audit(
        db,
        business_id=None,
        action="BUSINESS_DELETED",
        entity_type="business",
        entity_id=business_id,
        details=f"Deleted business '{name}'",
    )
    db.commit()
    return None
