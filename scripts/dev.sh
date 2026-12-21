#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "Starting GSTRecon FastAPI backend on http://127.0.0.1:8765 ..."
(cd "$ROOT/backend" && ./.venv/bin/python -m app.main) &
BACKEND_PID=$!

trap 'echo "Stopping backend..."; kill "$BACKEND_PID" 2>/dev/null || true' EXIT

echo "Starting GSTRecon Vite frontend on http://localhost:1420 ..."
cd "$ROOT/frontend"
npm run dev
