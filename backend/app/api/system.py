"""System health, diagnostics, backup, and restore endpoints."""

from __future__ import annotations

import platform
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.api.deps import require_local_auth
from app.core.config import APP_NAME, APP_VERSION, settings
from app.core.security import resolve_safe_path, sanitize_filename
from app.extraction.ocr import get_ocr_status
from app.services.backup_service import create_backup, list_backups, restore_backup

router = APIRouter(tags=["System"])


@router.get("/health")
def health_check():
    """Unauthenticated local liveness check for Tauri shell and monitoring."""
    return {
        "status": "ok",
        "app": APP_NAME,
        "version": APP_VERSION,
        "database_exists": settings.db_path.exists(),
    }


@router.get("/system/info", dependencies=[Depends(require_local_auth)])
def system_info():
    ocr = get_ocr_status()
    return {
        "app": APP_NAME,
        "version": APP_VERSION,
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "data_dir": str(settings.data_dir),
        "db_path": str(settings.db_path),
        "db_size_bytes": settings.db_path.stat().st_size if settings.db_path.exists() else 0,
        "ocr": ocr,
        "auth_enabled": bool(settings.auth_token),
        "host": settings.host,
        "port": settings.port,
    }


@router.post("/system/backup", dependencies=[Depends(require_local_auth)])
def run_backup():
    try:
        return create_backup()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Backup failed: {exc}") from exc


@router.get("/system/backups", dependencies=[Depends(require_local_auth)])
def get_backups():
    return list_backups()


@router.get("/system/backups/{filename}/download", dependencies=[Depends(require_local_auth)])
def download_backup(filename: str):
    safe = sanitize_filename(filename, "backup.zip")
    fp = resolve_safe_path(settings.backups_dir, safe)
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Backup file not found.")
    return FileResponse(path=str(fp), media_type="application/zip", filename=safe)


@router.post("/system/restore", dependencies=[Depends(require_local_auth)])
async def run_restore(file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Backup archive is empty.")
    if len(data) > settings.max_backup_size_bytes:
        raise HTTPException(status_code=413, detail="Backup archive exceeds size limit.")

    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)

    try:
        result = restore_backup(tmp_path)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Restore failed: {exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)
