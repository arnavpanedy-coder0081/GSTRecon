"""Security helpers: path validation, hashing, upload validation, auth tokens."""

from __future__ import annotations

import hashlib
import re
import secrets
from pathlib import Path
from typing import BinaryIO

from fastapi import HTTPException, status

SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
PDF_MAGIC = b"%PDF-"


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def verify_token(provided: str | None, expected: str | None) -> bool:
    if not expected:
        return True
    if not provided:
        return False
    return secrets.compare_digest(provided, expected)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_stream(stream: BinaryIO, chunk_size: int = 65536) -> str:
    digest = hashlib.sha256()
    pos = stream.tell()
    stream.seek(0)
    while True:
        chunk = stream.read(chunk_size)
        if not chunk:
            break
        digest.update(chunk)
    stream.seek(pos)
    return digest.hexdigest()


def sanitize_filename(filename: str | None, default: str = "upload") -> str:
    """Strip directories and unsafe characters from an uploaded filename."""
    if not filename:
        return default
    name = Path(filename.replace("\\", "/")).name
    name = SAFE_NAME_RE.sub("_", name).strip("._")
    if not name:
        return default
    return name[:120]


def resolve_safe_path(base_dir: Path, target_path: str | Path) -> Path:
    """Ensure target_path resides strictly inside base_dir (prevents path traversal)."""
    base = base_dir.resolve()
    candidate = (base / target_path).resolve() if not Path(target_path).is_absolute() else Path(target_path).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file path.",
        ) from exc
    return candidate


def validate_pdf_bytes(data: bytes, max_size: int) -> None:
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
    if len(data) > max_size:
        raise HTTPException(
            status_code=413,
            detail=f"PDF file exceeds maximum allowed size of {max_size // (1024 * 1024)} MB.",
        )
    # Some valid PDFs have leading whitespace/BOM before %PDF-
    header = data[:1024]
    if PDF_MAGIC not in header:
        raise HTTPException(status_code=400, detail="File is not a valid PDF document.")


def validate_csv_bytes(data: bytes, filename: str | None, max_size: int) -> None:
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")
    if len(data) > max_size:
        raise HTTPException(
            status_code=413,
            detail=f"CSV file exceeds maximum allowed size of {max_size // (1024 * 1024)} MB.",
        )
    ext = Path(filename or "").suffix.lower()
    if ext and ext not in {".csv", ".txt"}:
        raise HTTPException(status_code=400, detail="Only .csv files are supported for bank statements.")
    # Reject obviously binary payloads (null bytes in non-UTF-16 files)
    sample = data[:4096]
    if b"\x00" in sample and not (sample.startswith(b"\xff\xfe") or sample.startswith(b"\xfe\xff")):
        raise HTTPException(status_code=400, detail="Uploaded file appears to be binary, not CSV text.")
