# InvoiceIQ — Automated Invoice & GST Reconciliation Desktop Application

**InvoiceIQ** is an offline-first, cross-platform desktop application for small businesses, freelancers, and accountants to automate matching GST PDF invoices with CSV bank statements.

## Dashboard Preview

![Financial reconciliation dashboard showing sample invoices and transactions](docs/images/dashboard.png)

The dashboard displays invoice totals, bank transactions, reconciliation rates, and monthly summaries. The preview uses fictional sample data.

## Key Capabilities

- **Multi-Business Profiles**: Strictly isolated invoices, bank statements, transactions, matching rules, discrepancies, and reports per business with Indian GSTIN validation.
- **Invoice PDF & OCR Extraction**: Single & bulk drag-and-drop PDF upload with SHA-256 duplicate prevention, PyMuPDF embedded text + table extraction, optional Tesseract OCR fallback for scanned PDFs, official mod-36 GSTIN checksum validation, tax arithmetic verification, inline PDF preview, and manual field correction.
- **Flexible Bank CSV Import**: Automatic encoding and delimiter detection, preamble banner-row skipping, auto-suggested column mapping, manual mapping UI supporting both separate Debit/Credit and single Amount + Dr/Cr formats, row-level validation reporting, and duplicate transaction fingerprinting.
- **Explainable Hybrid Reconciliation Engine**: Exact `Decimal` (paise-backed SQLite) math supporting Exact Match, Strong Candidate, Partial Payment (multi-transaction accumulation), Overpayment, Duplicate Payment alerts, Duplicate Invoice/Transaction flags, Unmatched Invoices, Unmapped Bank Credits, Manual Linking, and Multi-Invoice Split Allocation — with strict over-allocation prevention and full evidence breakdowns.
- **Discrepancy Management**: Filter, search, inspect, annotate, and resolve discrepancies with audited history.
- **Reporting & Exports**: Styled executive PDF (ReportLab), multi-sheet formatted Excel `.xlsx` (OpenPyXL), and UTF-8 CSV reports with full reconciliation sections.
- **Persistent Background Jobs**: SQLite-backed job queue with progress tracking, safe cancellation, retry, and crash recovery on restart.
- **Security & Backup**: Localhost-only API binding, optional per-launch CSPRNG token authentication (injected by Tauri 2), restricted CORS, path traversal protection, magic-byte upload validation, masked logging, and SHA-256 verified ZIP backup & restore.
- **Cross-Platform Packaging**: Tauri 2 desktop shell + PyInstaller backend sidecar configuration + GitHub Actions workflows for Windows (`.exe`/`.msi`), macOS (`.dmg`/`.app`), and Linux (`AppImage`/`.deb`).

## Quick Start (Development)

### Windows
```powershell
.\scripts\dev.ps1
```

### macOS / Linux
```bash
./scripts/dev.sh
```

> **Note on `&` in Windows directory names**: npm `.cmd` shims can break when a workspace folder path contains `&`. Run Vite/Vitest/TypeScript via `node node_modules/...` (already handled in `scripts/dev.ps1`).

## Running Tests

### Backend (Pytest)
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v --cov=app --cov-report=term-missing
```

### Frontend (Vitest + TypeScript + Build)
```powershell
cd frontend
node node_modules/typescript/bin/tsc --noEmit
node node_modules/vitest/vitest.mjs run
node node_modules/vite/bin/vite.js build
```

## Documentation Index

- [Development Status](DEVELOPMENT_STATUS.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Development Guide](docs/DEVELOPMENT.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [Testing Guide](docs/TESTING.md)
- [Build & Packaging Instructions](docs/BUILD_INSTRUCTIONS.md)
- [Security Architecture](docs/SECURITY.md)
- [Changelog](docs/CHANGELOG.md)
