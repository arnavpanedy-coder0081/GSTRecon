# GSTRecon Architecture

## Overview

GSTRecon uses a **local-first, offline-capable desktop architecture** with strict separation of concerns:

```
┌───────────────────────────────────────────────────────────┐
│                   Tauri 2 Desktop Shell                   │
│  - Window lifecycle & native permissions                  │
│  - Ephemeral port + CSPRNG per-launch session token       │
│  - Spawns & cleanly terminates FastAPI sidecar            │
└─────────────────────────┬─────────────────────────────────┘
                          │ localhost HTTP + X-GSTRecon-Token
┌─────────────────────────▼─────────────────────────────────┐
│             React + TypeScript + Tailwind UI              │
│  - 10 integrated screens (HashRouter)                     │
│  - Recharts dashboards, drag-and-drop uploads, polling    │
└─────────────────────────┬─────────────────────────────────┘
                          │ REST API (/api/v1/*)
┌─────────────────────────▼─────────────────────────────────┐
│                  FastAPI Local Backend                    │
│  - Pydantic v2 validation & security middleware           │
│  - PDF/OCR Extractor (PyMuPDF + Tesseract)                │
│  - Bank CSV Processor (Pandas)                            │
│  - Hybrid Reconciliation Engine (Decimal + RapidFuzz)     │
│  - Report Exporters (ReportLab, OpenPyXL, CSV)            │
│  - Persistent Background Worker (SQLite job queue)        │
└─────────────────────────┬─────────────────────────────────┘
                          │ SQLAlchemy ORM (WAL, FK=ON)
┌─────────────────────────▼─────────────────────────────────┐
│                SQLite + Local File Storage                │
│  - OS App Data Directory (never inside install folder)    │
│  - Exact minor-unit integer paise monetary storage        │
└───────────────────────────────────────────────────────────┘
```

## Key Architectural Decisions

1. **Exact Monetary Math (`MoneyType`)**: SQLite stores floats for `NUMERIC`, so GSTRecon stores all monetary values as exact 64-bit integer paise (`* 100`) exposed as Python `Decimal(0.01)`. On PostgreSQL (future multi-user migration), `MoneyType` switches transparently to `NUMERIC(18, 2)`.
2. **Read-Before-Write Reconciliation**: The reconciliation engine pre-scores all invoice-transaction candidates in a strictly read-only phase so background progress updates never trigger SQLite single-writer locks, then commits all updates atomically.
3. **Human-in-the-Loop Financial Safety**: Uncertain matches (`STRONG_CANDIDATE`, `PARTIAL_PAYMENT`, `OVERPAYMENT`, `DUPLICATE_PAYMENT`, `MANUAL_REVIEW_REQUIRED`) are never auto-approved. `APPROVED` and `REJECTED` decisions are preserved across reconciliation re-runs.
4. **Reference Priority**: If a bank credit narration strongly cites a specific invoice number (even as a partial payment), coincidental amount-only matches against unrelated invoices are suppressed.
