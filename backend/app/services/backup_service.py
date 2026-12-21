"""Safe SQLite + storage backup and restore service with SHA-256 verification."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import APP_VERSION, settings
from app.database.migrations import run_migrations
from app.database.session import dispose_engine, init_engine


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_backup(target_name: str | None = None) -> dict[str, object]:
    """Create a consistent ZIP backup of the SQLite database and uploaded storage."""
    settings.ensure_directories()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = target_name or f"gstrecon_backup_{timestamp}.zip"
    if not filename.endswith(".zip"):
        filename += ".zip"
    backup_path = (settings.backups_dir / Path(filename).name).resolve()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_db = Path(tmpdir) / "gstrecon.db"
        # Use SQLite online backup API for WAL-safe consistency
        src_conn = sqlite3.connect(str(settings.db_path))
        dst_conn = sqlite3.connect(str(tmp_db))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
            src_conn.close()

        manifest: dict[str, object] = {
            "app": "GSTRecon",
            "version": APP_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "files": {},
        }
        files_map: dict[str, str] = {}

        with zipfile.ZipFile(backup_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(tmp_db, arcname="gstrecon.db")
            files_map["gstrecon.db"] = _sha256_file(tmp_db)

            for folder_name in ("invoices", "statements", "reports"):
                folder = settings.storage_dir / folder_name
                if not folder.exists():
                    continue
                for file_path in folder.rglob("*"):
                    if file_path.is_file():
                        arcname = f"storage/{file_path.relative_to(settings.storage_dir).as_posix()}"
                        zf.write(file_path, arcname=arcname)
                        files_map[arcname] = _sha256_file(file_path)

            manifest["files"] = files_map
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))

    return {
        "filename": backup_path.name,
        "size_bytes": backup_path.stat().st_size,
        "file_count": len(files_map),
        "created_at": manifest["created_at"],
    }


def list_backups() -> list[dict[str, object]]:
    settings.ensure_directories()
    items = []
    for p in sorted(settings.backups_dir.glob("*.zip"), key=lambda x: x.stat().st_mtime, reverse=True):
        items.append({
            "filename": p.name,
            "size_bytes": p.stat().st_size,
            "created_at": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat(),
        })
    return items


def restore_backup(zip_path: Path) -> dict[str, object]:
    """Validate and safely restore a GSTRecon backup ZIP archive."""
    if not zip_path.exists() or not zipfile.is_zipfile(zip_path):
        raise ValueError("Invalid backup archive file.")

    with tempfile.TemporaryDirectory() as tmpdir:
        extract_dir = Path(tmpdir) / "extract"
        extract_dir.mkdir()

        with zipfile.ZipFile(zip_path, "r") as zf:
            # Prevent zip-slip path traversal
            for member in zf.infolist():
                target = (extract_dir / member.filename).resolve()
                try:
                    target.relative_to(extract_dir.resolve())
                except ValueError as exc:
                    raise ValueError("Backup archive contains unsafe file paths.") from exc
                if member.is_dir():
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member) as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)

        manifest_file = extract_dir / "manifest.json"
        if not manifest_file.exists():
            raise ValueError("Backup archive is missing manifest.json.")

        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        if manifest.get("app") != "GSTRecon":
            raise ValueError("Archive is not a valid GSTRecon backup.")

        files_map: dict[str, str] = manifest.get("files", {})
        if "gstrecon.db" not in files_map:
            raise ValueError("Backup archive does not contain a database file.")

        # Verify SHA-256 checksums of every file in manifest
        for rel, expected_hash in files_map.items():
            fp = (extract_dir / rel).resolve()
            if not fp.exists():
                raise ValueError(f"Backup archive is missing expected file: {rel}")
            actual_hash = _sha256_file(fp)
            if actual_hash != expected_hash:
                raise ValueError(f"Checksum mismatch for {rel}. Backup may be corrupted.")

        # Validate SQLite integrity before swapping
        restored_db = extract_dir / "gstrecon.db"
        conn = sqlite3.connect(str(restored_db))
        try:
            check = conn.execute("PRAGMA integrity_check").fetchone()
            if not check or check[0] != "ok":
                raise ValueError("Backup database failed SQLite integrity check.")
        finally:
            conn.close()

        # Keep a pre-restore safety snapshot
        safety_backup = settings.backups_dir / f"pre_restore_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.zip"
        if settings.db_path.exists():
            create_backup(safety_backup.name)

        # Dispose connections, replace DB and storage atomically where possible
        dispose_engine()
        for wal_suffix in ("-wal", "-shm"):
            wal_file = Path(str(settings.db_path) + wal_suffix)
            if wal_file.exists():
                wal_file.unlink()
        shutil.copy2(restored_db, settings.db_path)

        restored_storage = extract_dir / "storage"
        if restored_storage.exists():
            for folder_name in ("invoices", "statements", "reports"):
                src_folder = restored_storage / folder_name
                dst_folder = settings.storage_dir / folder_name
                if dst_folder.exists():
                    shutil.rmtree(dst_folder)
                if src_folder.exists():
                    shutil.copytree(src_folder, dst_folder)
                else:
                    dst_folder.mkdir(parents=True, exist_ok=True)

        engine = init_engine(settings.db_path)
        run_migrations(engine)

    return {
        "restored": True,
        "version": manifest.get("version"),
        "restored_files": len(files_map),
        "safety_backup": safety_backup.name if safety_backup.exists() else None,
    }
