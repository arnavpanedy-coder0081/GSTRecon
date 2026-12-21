# Start GSTRecon locally in development mode (Windows PowerShell)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "Starting GSTRecon FastAPI backend on http://127.0.0.1:8765 ..." -ForegroundColor Cyan
$backendProc = Start-Process -FilePath "$root\backend\.venv\Scripts\python.exe" `
    -ArgumentList "-m", "app.main" `
    -WorkingDirectory "$root\backend" `
    -PassThru

try {
    Write-Host "Starting GSTRecon Vite frontend on http://localhost:1420 ..." -ForegroundColor Cyan
    Set-Location "$root\frontend"
    node "node_modules/vite/bin/vite.js"
} finally {
    Write-Host "Stopping backend process..." -ForegroundColor Yellow
    if ($backendProc -and !$backendProc.HasExited) {
        Stop-Process -Id $backendProc.Id -Force
    }
}
