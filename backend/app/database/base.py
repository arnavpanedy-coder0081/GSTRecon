"""SQLAlchemy declarative base and exact monetary column type."""

from __future__ import annotations

from decimal import Decimal
from sqlalchemy import BigInteger, Numeric
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import TypeDecorator

from app.core.money import from_paise, to_decimal, to_paise


class Base(DeclarativeBase):
    pass


class MoneyType(TypeDecorator):
    """Stores monetary values as exact integer minor units (paise) on SQLite
    and NUMERIC(18, 2) on PostgreSQL, exposing Python Decimal(0.01).
    """

    impl = BigInteger
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Numeric(18, 2))
        return dialect.type_descriptor(BigInteger())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return to_decimal(value)
        return to_paise(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return to_decimal(value)
        return from_paise(int(value))
