# Development Guide

## Prerequisites

- Python 3.11+ (tested locally with Python 3.15 in `backend/.venv`)
- Node.js 20+ and npm (tested locally with Node v24.21.0)
- Optional: Tesseract OCR for scanned PDF extraction
- Optional (for native desktop shell builds): Rust toolchain (`rustup`), Tauri 2 CLI, platform C/C++ build tools

## Local Setup

### Backend
```powershell
python -m venv backend/.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
backend\.venv\Scripts\python.exe -m app.main
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

Or run both together via:
- Windows: `.\scripts\dev.ps1`
- macOS/Linux: `./scripts/dev.sh`

## Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `GSTRECON_HOST` | `127.0.0.1` | Local bind host (non-localhost values forced to `127.0.0.1`) |
| `GSTRECON_PORT` | `8765` | Local API port |
| `GSTRECON_AUTH_TOKEN` | *(unset)* | When set, requires `X-GSTRecon-Token` header on protected routes |
| `GSTRECON_DATA_DIR` | OS app-data dir | Overrides database and storage location |
| `GSTRECON_DB_PATH` | `<data_dir>/gstrecon.db` | Overrides SQLite database path |
| `TESSERACT_CMD` | auto-detect | Explicit path to `tesseract` binary |
