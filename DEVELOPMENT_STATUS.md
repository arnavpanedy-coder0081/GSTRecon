# GSTRecon Development Status

Last updated: 2026-12-20

## Summary

Core backend, SQLite database layer, PDF/OCR extraction engine, Pandas CSV importer, explainable hybrid reconciliation engine, persistent background worker queue, PDF/CSV/Excel report exporters, SHA-256 backup/restore, React/TypeScript/Tailwind frontend (all 10 screens), Tauri 2 desktop shell, PyInstaller sidecar spec, GitHub Actions CI/CD workflows, and complete documentation have been implemented.

## Completed Features

- [x] Project structure matching TRD (`desktop/`, `frontend/`, `backend/`, `scripts/`, `docs/`, `.github/workflows/`)
- [x] OS-specific local app-data storage paths (`%APPDATA%\GSTRecon`, `~/Library/Application Support/GSTRecon`, `~/.local/share/gstrecon`)
- [x] SQLAlchemy ORM + SQLite WAL + Foreign Keys + versioned migration runner + paise-backed exact `MoneyType`
- [x] Business Profile CRUD with strict data isolation and GSTIN format validation
- [x] Invoice bulk PDF upload, SHA-256 duplicate prevention, magic-byte validation, inline preview, search/filter, manual correction, reprocess, delete
- [x] PyMuPDF embedded text + table extraction, Indian GST regexes, official mod-36 GSTIN checksum validation, tax math checks, confidence scoring
- [x] Tesseract OCR integration with graceful detection and non-fabricating `NEEDS_MANUAL_REVIEW` fallback
- [x] Bank statement CSV upload, encoding/delimiter detection, banner-row skipping, auto-suggested column mapping, manual mapping UI, split Debit/Credit & single Amount+Dr/Cr modes, invalid row reporting, duplicate transaction fingerprinting
- [x] Hybrid rule-based + fuzzy reconciliation engine (`rapidfuzz` + `Decimal` exact math)
- [x] Exact Match, Strong Candidate, Partial Payment (multi-transaction), Overpayment, Duplicate Payment, Duplicate Invoice/Transaction, Unmatched Invoice, Unmapped Bank Credit, Manual Review Required
- [x] Explainable match evidence breakdown (reference, amount, date, name, GSTIN)
- [x] Manual linking & multi-invoice split allocation with strict over-allocation guards (HTTP 409)
- [x] Discrepancy management screen with filtering, search, notes, and resolution workflow
- [x] Persistent SQLite background job queue with progress bar, cancellation, retry, and startup crash recovery
- [x] Real-data Dashboard with 10 KPIs, 4 Recharts visualizations, and audited recent activity
- [x] Executive PDF (ReportLab), multi-sheet Excel `.xlsx` (OpenPyXL), and UTF-8 CSV report exports + history download
- [x] Settings screen (INR default, DD-MM-YYYY default, light/dark theme, matching thresholds, OCR toggle, privacy log masking, system diagnostics, audit log viewer)
- [x] Consistent SQLite online backup + storage ZIP archive with SHA-256 manifest verification, zip-slip protection, integrity check, and pre-restore safety snapshot
- [x] Localhost-only API binding, restricted CORS, per-launch token auth middleware, security headers, sensitive log masking
- [x] Tauri 2 desktop shell (`Cargo.toml`, `tauri.conf.json`, `capabilities/default.json`, `src/lib.rs`, `src/main.rs`, generated PNG/ICO icons)
- [x] PyInstaller sidecar spec (`desktop/configuration/backend.spec`) & cross-platform build script (`scripts/build_backend.py`)
- [x] GitHub Actions CI & Windows/macOS/Linux release matrix workflows

## Test Results (Verified Locally on Windows)

- **Backend (`pytest`)**: **14 passed, 0 failed** (2.87s) — covers money/paise math, security/path traversal/masking, GSTIN checksum & date parsing, digital PDF extraction, blank/scanned non-fabrication, multi-format CSV parsing, reconciliation accuracy (exact, partial accumulation, overpayment, duplicate alert, unmatched, unmapped), full API lifecycle, double-allocation prevention, PDF/CSV/Excel report exports, backup & restore, and auth token enforcement.
- **Frontend TypeScript (`tsc --noEmit`)**: **Passed (0 errors)**
- **Frontend Unit/Component Tests (`vitest`)**: **4 passed, 0 failed**
- **Frontend Production Build (`vite build`)**: **Passed** (`dist/` generated)

## Remaining / Environment-Limited Items (Honest Disclosure)

- **Rust / Cargo & Tauri Native Compilation**: `rustc` and `cargo` are not installed on this local Windows machine, so native `.exe`/`.msi` Tauri binary compilation could not be executed locally. The complete Tauri 2 shell and GitHub Actions release matrix (`windows-latest`, `macos-latest`, `ubuntu-22.04`) are ready to build and verify on machines/runners with Rust & platform SDKs installed.
- **macOS & Linux Builds**: Not executed locally (Windows host). Automated via `.github/workflows/release.yml`.
- **Tesseract OCR Binary**: `tesseract` executable is not installed on this local machine; OCR code path and graceful fallback (`NEEDS_MANUAL_REVIEW` with actionable message) are implemented and tested. Real image-to-text OCR accuracy should be verified once Tesseract is installed on the host/CI runner.

## Known Bugs

- None open in the tested backend or frontend suites.
- Minor non-blocking notice: npm Vite bundle emits a chunk-size advisory (>500 kB) due to Recharts; code-splitting can be added in a future optimization pass.
- Minor non-blocking notice: Windows folder names containing `&` break npm's `.cmd` bin wrappers; use `node node_modules/...` or avoid `&` in folder names.
