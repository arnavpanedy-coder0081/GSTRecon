# Security Architecture

GSTRecon handles sensitive business financial documents and is engineered with defense-in-depth local security:

1. **Localhost-Only Network Binding**: Backend binds strictly to `127.0.0.1` (any non-loopback override is coerced back to `127.0.0.1`).
2. **Per-Launch Ephemeral Auth Token**: Tauri 2 generates a 256-bit CSPRNG token on every launch and passes it to the FastAPI sidecar via `GSTRECON_AUTH_TOKEN`. All `/api/v1/*` routes except `/api/v1/health` require a matching `X-GSTRecon-Token` header verified with constant-time `secrets.compare_digest`.
3. **Restricted CORS & CSP**: Only explicit localhost/Tauri origins are permitted. Tauri CSP blocks arbitrary remote script/network origins.
4. **Upload Validation**: Enforces file size caps (25 MB PDF, 50 MB CSV, 250 MB backup ZIP), PDF magic-byte checks (`%PDF-`), CSV binary rejection, and filename sanitization.
5. **Path Traversal Protection**: All file reads, previews, downloads, and deletions pass through `resolve_safe_path()`. Backup restore rejects zip-slip entries.
6. **SQL Injection Prevention**: Parameterized SQLAlchemy ORM queries throughout.
7. **Sensitive Data Masking**: Rotating log files and audit log details automatically mask GSTINs, emails, phone numbers, and tokens.
8. **Offline-First Privacy**: Financial documents are stored strictly in the OS application-data directory and are never transmitted externally.
9. **Backup Integrity**: ZIP backups include a SHA-256 manifest verified before restore, run SQLite `PRAGMA integrity_check`, and save a pre-restore safety snapshot before overwriting local data.
