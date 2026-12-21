"""Application configuration and cross-platform storage paths."""

from __future__ import annotations

import os
import sys
from pathlib import Path


APP_NAME = "GSTRecon"
APP_VERSION = "1.0.0"


def get_default_data_dir() -> Path:
    """Return the platform-specific application data directory."""
    env_override = os.environ.get("GSTRECON_DATA_DIR")
    if env_override:
        return Path(env_override).expanduser().resolve()

    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "gstrecon"


class Settings:
    """Runtime settings for the local FastAPI backend."""

    def __init__(self) -> None:
        self.app_name: str = APP_NAME
        self.app_version: str = APP_VERSION
        self.host: str = os.environ.get("GSTRECON_HOST", "127.0.0.1")
        self.port: int = int(os.environ.get("GSTRECON_PORT", "8765"))
        self.auth_token: str | None = os.environ.get("GSTRECON_AUTH_TOKEN") or None
        self.max_pdf_size_bytes: int = int(os.environ.get("GSTRECON_MAX_PDF_MB", "25")) * 1024 * 1024
        self.max_csv_size_bytes: int = int(os.environ.get("GSTRECON_MAX_CSV_MB", "50")) * 1024 * 1024
        self.max_backup_size_bytes: int = int(os.environ.get("GSTRECON_MAX_BACKUP_MB", "250")) * 1024 * 1024
        self.max_bulk_upload_files: int = 100
        self.default_currency: str = "INR"
        self.default_date_format: str = "DD-MM-YYYY"

        self.allowed_origins: list[str] = [
            "http://localhost:1420",
            "http://127.0.0.1:1420",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "tauri://localhost",
            "http://tauri.localhost",
            "https://tauri.localhost",
        ]
        self.refresh_paths()

    def refresh_paths(self, custom_data_dir: Path | None = None) -> None:
        self.data_dir: Path = (custom_data_dir or get_default_data_dir()).expanduser().resolve()
        self.storage_dir: Path = self.data_dir / "storage"
        self.invoices_dir: Path = self.storage_dir / "invoices"
        self.statements_dir: Path = self.storage_dir / "statements"
        self.reports_dir: Path = self.storage_dir / "reports"
        self.backups_dir: Path = self.storage_dir / "backups"
        self.logs_dir: Path = self.data_dir / "logs"
        self.db_path: Path = Path(
            os.environ.get("GSTRECON_DB_PATH", str(self.data_dir / "gstrecon.db"))
        ).expanduser().resolve()

    def ensure_directories(self) -> None:
        for path in (
            self.data_dir,
            self.storage_dir,
            self.invoices_dir,
            self.statements_dir,
            self.reports_dir,
            self.backups_dir,
            self.logs_dir,
            self.db_path.parent,
        ):
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
