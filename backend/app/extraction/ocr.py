"""Optional Tesseract OCR integration with graceful local detection."""

from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path
from typing import Tuple

logger = logging.getLogger("gstrecon.ocr")

_cached_tesseract_cmd: str | None | bool = False


def find_tesseract_binary() -> str | None:
    """Locate the Tesseract executable across Windows, macOS, and Linux."""
    global _cached_tesseract_cmd
    if _cached_tesseract_cmd is not False:
        return _cached_tesseract_cmd  # type: ignore[return-value]

    env_cmd = os.environ.get("TESSERACT_CMD")
    if env_cmd and Path(env_cmd).is_file():
        _cached_tesseract_cmd = env_cmd
        return env_cmd

    found = shutil.which("tesseract")
    if found:
        _cached_tesseract_cmd = found
        return found

    candidates: list[Path] = []
    if sys.platform == "win32":
        candidates.extend([
            Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
            Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
            Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
        ])
    elif sys.platform == "darwin":
        candidates.extend([
            Path("/opt/homebrew/bin/tesseract"),
            Path("/usr/local/bin/tesseract"),
        ])
    else:
        candidates.extend([
            Path("/usr/bin/tesseract"),
            Path("/usr/local/bin/tesseract"),
        ])

    for path in candidates:
        if path.is_file():
            _cached_tesseract_cmd = str(path)
            return str(path)

    _cached_tesseract_cmd = None
    return None


def reset_tesseract_cache() -> None:
    global _cached_tesseract_cmd
    _cached_tesseract_cmd = False


def get_ocr_status() -> dict[str, object]:
    cmd = find_tesseract_binary()
    version = None
    if cmd:
        try:
            import pytesseract

            pytesseract.pytesseract.tesseract_cmd = cmd
            version = str(pytesseract.get_tesseract_version())
        except Exception as exc:
            logger.warning("Tesseract found at %s but failed version check: %s", cmd, exc)
            return {"available": False, "path": cmd, "version": None, "error": str(exc)}
    return {"available": bool(cmd), "path": cmd, "version": version}


def ocr_pdf_pages(pdf_path: Path, max_pages: int = 10, dpi: int = 250) -> Tuple[str, list[str]]:
    """Render PDF pages with PyMuPDF and run Tesseract OCR on each page.

    Returns (extracted_text, notes).
    """
    notes: list[str] = []
    cmd = find_tesseract_binary()
    if not cmd:
        notes.append(
            "Scanned PDF detected, but Tesseract OCR is not installed on this system. "
            "Install Tesseract OCR or enter invoice fields manually."
        )
        return "", notes

    try:
        import pymupdf
        from PIL import Image
        import io
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = cmd
        texts: list[str] = []

        with pymupdf.open(str(pdf_path)) as doc:
            pages_to_scan = min(len(doc), max_pages)
            if len(doc) > max_pages:
                notes.append(f"OCR scanned first {max_pages} of {len(doc)} pages.")
            for i in range(pages_to_scan):
                page = doc[i]
                pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                page_text = pytesseract.image_to_string(img, config="--oem 3 --psm 6")
                if page_text and page_text.strip():
                    texts.append(page_text)

        return "\n".join(texts), notes
    except Exception as exc:
        logger.exception("OCR processing failed for %s", pdf_path.name)
        notes.append(f"OCR processing failed: {exc}")
        return "", notes
