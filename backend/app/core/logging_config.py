"""Structured logging with sensitive financial/PII data masking."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

GSTIN_RE = re.compile(r"\b([0-9]{2}[A-Z]{5})[0-9]{4}([A-Z][1-9A-Z]Z[0-9A-Z])\b")
EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]{1,2})[A-Za-z0-9._%+-]*(@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
PHONE_RE = re.compile(r"(?<!\d)(\+?\d{2}[-\s]?)?\d{6}(\d{4})(?!\d)")
TOKEN_RE = re.compile(r"(?i)(token|authorization|secret|password)([\"']?\s*[:=]\s*[\"']?)([^\"'\s,}]+)")


def mask_sensitive(text: str) -> str:
    text = GSTIN_RE.sub(r"\1****\2", text)
    text = EMAIL_RE.sub(r"\1***\2", text)
    text = PHONE_RE.sub(r"******\2", text)
    text = TOKEN_RE.sub(r"\1\2***", text)
    return text


class MaskingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            record.msg = mask_sensitive(msg)
            record.args = ()
        except Exception:
            pass
        return True


def setup_logging(logs_dir: Path | None = None, level: int = logging.INFO) -> None:
    root = logging.getLogger("gstrecon")
    if root.handlers:
        return
    root.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    mask_filter = MaskingFilter()

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(mask_filter)
    root.addHandler(console)

    if logs_dir is not None:
        try:
            logs_dir.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                logs_dir / "gstrecon.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            file_handler.addFilter(mask_filter)
            root.addHandler(file_handler)
        except OSError:
            root.warning("Could not initialize file log handler.")
