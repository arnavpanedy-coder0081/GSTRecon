# Testing Guide

## Backend Tests (Pytest)

Run from `backend/`:
```powershell
.\.venv\Scripts\pytest.exe -v --cov=app --cov-report=term-missing
```

Test suites:
- `tests/test_core_and_security.py`: Indian currency parsing, paise round-trip floating-point safety, token verification, path traversal prevention, PDF/CSV upload validation, sensitive log masking.
- `tests/test_extraction_and_csv.py`: Official Indian GSTIN mod-36 checksum validation, date normalization, real generated GST invoice PDF extraction via PyMuPDF, non-fabricating fallback on blank/scanned PDFs, HDFC-style CSV with banner rows & invalid rows, semicolon-delimited single Amount + Dr/Cr CSV.
- `tests/test_reconciliation_engine.py`: Exact match, multi-transaction partial payment accumulation, overpayment, duplicate payment alert against matched invoice, unmatched invoice, unmapped credit, and human-in-the-loop pending review invariant.
- `tests/test_api_integration.py`: Full end-to-end API lifecycle (business → bulk PDF upload → extraction job → duplicate skip → PDF preview → CSV upload & import → reconciliation job → approve match → 409 double-allocation guard → real dashboard metrics → PDF/CSV/Excel report exports → backup & restore → auth token enforcement).

## Frontend Tests (Vitest)

Run from `frontend/`:
```powershell
node node_modules/typescript/bin/tsc --noEmit
node node_modules/vitest/vitest.mjs run
```

## Latest Local Results
- Backend Pytest: **14/14 passed**
- Frontend TypeScript: **0 errors**
- Frontend Vitest: **4/4 passed**
- Frontend Vite Production Build: **Succeeded**
