"""Versioned SQLite schema migration runner."""

from __future__ import annotations

import logging
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.database.base import Base
import app.models  # noqa: F401 - register models with Base.metadata

logger = logging.getLogger("gstrecon.migrations")

DEFAULT_SETTINGS = {
    "currency": "INR",
    "date_format": "DD-MM-YYYY",
    "theme": "light",
    "privacy_mask_logs": "true",
    "auto_run_ocr": "true",
    "skip_duplicate_imports": "true",
    "storage_location": "",
}


def run_migrations(engine: Engine) -> None:
    """Create tables if missing and apply incremental schema migrations."""
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        existing = {
            row[0]
            for row in conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
        }

        if 1 not in existing:
            conn.execute(
                text(
                    "INSERT INTO schema_migrations (version, description, applied_at) "
                    "VALUES (:v, :d, CURRENT_TIMESTAMP)"
                ),
                {"v": 1, "d": "Initial GSTRecon schema with paise-backed exact monetary columns"},
            )
            logger.info("Applied schema migration v1")

        # Seed default application settings idempotently
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                text(
                    "INSERT OR IGNORE INTO app_settings (key, value, updated_at) "
                    "VALUES (:k, :v, CURRENT_TIMESTAMP)"
                ),
                {"k": key, "v": value},
            )
