# API Documentation

Base URL: `http://127.0.0.1:<port>/api/v1`

When `GSTRECON_AUTH_TOKEN` is enabled (always true inside the Tauri desktop shell), include header `X-GSTRecon-Token: <token>` on every endpoint except `GET /api/v1/health`.

Interactive OpenAPI docs are automatically served at `/docs` when running the backend directly.

## Businesses
- `POST /businesses` — Create business profile (`business_name`, optional valid `gstin`, `email`, `phone`, `address`)
- `GET /businesses` — List all business profiles with invoice/transaction counts
- `GET /businesses/{id}` — Retrieve business details
- `PUT /businesses/{id}` — Update business profile
- `DELETE /businesses/{id}` — Cascade delete business and its records

## Invoices
- `POST /invoices/upload` — Multipart bulk PDF upload (`business_id`, `category`, `files[]`), queues background extraction
- `GET /invoices?business_id=&search=&status=&extraction_status=&category=` — List & filter invoices
- `GET /invoices/{id}` — Invoice details including `allocated_amount` & `remaining_amount`
- `GET /invoices/{id}/file` — Safe inline PDF preview stream
- `PUT /invoices/{id}` — Manual correction of extracted fields
- `POST /invoices/{id}/reprocess` — Queue PDF re-extraction job
- `DELETE /invoices/{id}` — Delete invoice record and PDF file

## Bank Statements & Transactions
- `POST /statements/upload` — Upload CSV, returns detected encoding/delimiter, suggested mapping, sample rows
- `GET /statements/{id}/preview` — Re-fetch preview & mapping suggestions
- `POST /statements/{id}/import` — Parse & store normalized transactions using `ColumnMapping`
- `GET /statements?business_id=` — List statements
- `DELETE /statements/{id}` — Delete statement and its transactions
- `GET /transactions?business_id=&statement_id=&search=&type=&status=` — Query normalized ledger
- `GET /transactions/{id}` — Single transaction with available unallocated credit

## Reconciliation
- `POST /reconciliation/start` — Queue background reconciliation job
- `GET /reconciliation/jobs/{id}` — Poll reconciliation job status
- `GET /reconciliation/results?business_id=&match_status=&review_status=` — List matches with full evidence JSON
- `GET /reconciliation/discrepancies?business_id=&discrepancy_type=&resolution_status=` — List discrepancies
- `POST /reconciliation/matches/{id}/approve` — Approve match (with over-allocation guard)
- `POST /reconciliation/matches/{id}/reject` — Reject match (excluded from future runs)
- `POST /reconciliation/matches/manual` — Manually link & approve one invoice and transaction
- `POST /reconciliation/allocations/multi-invoice` — Split one credit across multiple invoices (guards total <= available)
- `GET /reconciliation/rules/{business_id}` / `PUT /reconciliation/rules/{business_id}` — Read/update matching rules

## Discrepancies
- `GET /discrepancies?business_id=&discrepancy_type=&resolution_status=&search=` — List discrepancies
- `PUT /discrepancies/{id}` — Update resolution status (`OPEN`, `IN_REVIEW`, `RESOLVED`, `DISMISSED`) and notes

## Dashboard & Jobs
- `GET /dashboard/{business_id}` — Real KPIs, 4 chart series, and recent audit activity
- `GET /jobs?business_id=` — List recent background jobs
- `GET /jobs/{id}` — Poll single job
- `POST /jobs/{id}/cancel` — Cooperative cancellation
- `POST /jobs/{id}/retry` — Retry failed/cancelled job

## Reports
- `GET /reports/summary?business_id=&period_start=&period_end=` — Live aggregated report JSON
- `POST /reports/export/pdf` — Generate & stream styled ReportLab PDF
- `POST /reports/export/csv` — Generate & stream UTF-8 BOM CSV
- `POST /reports/export/excel` — Generate & stream multi-sheet OpenPyXL `.xlsx`
- `GET /reports/history?business_id=` — Export history
- `GET /reports/{id}/download` — Re-download previously generated report

## Settings & System
- `GET /settings` / `PUT /settings` — Global app settings
- `GET /settings/audit-logs?business_id=` — Masked application audit logs
- `GET /health` — Unauthenticated liveness check
- `GET /system/info` — Platform, Python, DB size, OCR availability, binding info
- `POST /system/backup` — Create WAL-safe SHA-256 verified ZIP backup
- `GET /system/backups` — List local backup archives
- `GET /system/backups/{filename}/download` — Download backup ZIP
- `POST /system/restore` — Validate & restore uploaded backup ZIP (with pre-restore snapshot)
