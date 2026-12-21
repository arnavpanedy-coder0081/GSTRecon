# Changelog

## [1.0.0] - 2026-12-20

### Added
- Complete offline-first GSTRecon desktop application architecture (FastAPI + SQLite + React/TypeScript + Tauri 2).
- Multi-business profile isolation with Indian GSTIN validation.
- Digital PDF and optional Tesseract OCR invoice extraction pipeline with mod-36 GSTIN checksum validation and tax arithmetic checks.
- Flexible Pandas bank CSV import with auto encoding/delimiter detection, banner skipping, and manual column mapping UI.
- Explainable hybrid reconciliation engine supporting Exact Match, Strong Candidate, Partial Payments (multi-transaction), Overpayments, Duplicate Payment/Invoice/Transaction alerts, Unmatched Invoices, Unmapped Credits, Manual Linking, and Multi-Invoice Split Allocation.
- Persistent SQLite-backed background job queue with progress, cancel, retry, and restart recovery.
- Real-data Dashboard with 10 KPIs and 4 Recharts visualizations.
- PDF (ReportLab), multi-sheet Excel XLSX (OpenPyXL), and CSV report exporters with export history.
- SHA-256 verified ZIP backup & restore with WAL-safe SQLite online backup API.
- Automated Pytest and Vitest suites, PyInstaller sidecar spec, and GitHub Actions cross-platform CI/CD workflows.

### Fixed During Verification
- Corrected official Indian GSTIN mod-36 check digit alternating factor initialization (`1` instead of `2`).
- Prevented SQLite self-lock deadlock during reconciliation by separating read-only scoring + progress updates from the atomic write transaction.
- Suppressed coincidental amount-only matches when a bank credit explicitly cites a different invoice number (preserving multi-payment partial reconciliation accuracy).
- Replaced deprecated `fitz` import with `pymupdf`.
