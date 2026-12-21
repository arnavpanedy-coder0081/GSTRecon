# Database Schema

Engine: **SQLite 3** (WAL mode, `PRAGMA foreign_keys=ON`, `busy_timeout=10000`).  
ORM: **SQLAlchemy 2.x** with exact integer paise `MoneyType`.

## Tables

| Table | Purpose | Key Constraints & Indexes |
|---|---|---|
| `businesses` | Isolated business profiles | Indexed `business_name`, `gstin` |
| `invoices` | Uploaded PDF invoices & extracted GST fields | `UNIQUE(business_id, file_hash)`, indexes on `(business_id, invoice_date)`, `(business_id, invoice_number)`, `extraction_status`, `reconciliation_status` |
| `bank_statements` | Uploaded CSV bank statements & import summary | `UNIQUE(business_id, file_hash)` |
| `transactions` | Normalized bank debit/credit rows | Indexes on `(business_id, transaction_date)`, `(business_id, transaction_hash)`, `(business_id, reference_number)`, `reconciliation_status` |
| `reconciliation_matches` | Proposed, approved, rejected & manual allocations | Indexes on `(business_id, match_status, review_status)`, `invoice_id`, `transaction_id` |
| `reconciliation_jobs` | Persistent background worker job queue | Indexed `job_type`, `job_status`, `business_id` |
| `discrepancies` | Auto-detected & manually reviewed discrepancies | Index on `(business_id, discrepancy_type, resolution_status)` |
| `matching_rules` | Per-business matching tolerances & thresholds | `UNIQUE(business_id)` |
| `audit_logs` | Masked history of user & system actions | Indexed `business_id`, `action` |
| `app_settings` | Global key-value preferences | Primary key `key` |
| `report_records` | Generated report file metadata | Indexed `business_id` |
| `schema_migrations` | Versioned migration tracking | Primary key `version` |
