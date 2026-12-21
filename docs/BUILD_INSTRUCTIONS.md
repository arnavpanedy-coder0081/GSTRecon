# Build & Packaging Instructions

GSTRecon packages as a native desktop app using **Tauri 2** wrapping the **React** frontend (`frontend/dist`) and a bundled **PyInstaller** FastAPI sidecar executable (`gstrecon-backend`).

## Output Targets

- **Windows**: `.exe` (NSIS installer), `.msi`
- **macOS**: `.dmg`, `.app` bundle
- **Linux**: `.AppImage`, `.deb`

## Building Manually

### 1. Build the Python backend sidecar
```bash
pip install -r backend/requirements.txt pyinstaller
python scripts/build_backend.py
```
This builds the standalone binary using `desktop/configuration/backend.spec` and copies it with the Rust target triple into `desktop/src-tauri/binaries/`.

### 2. Build the React frontend
```bash
cd frontend
npm install
npm run build
```

### 3. Build the Tauri 2 desktop bundle
Requires Rust toolchain (`rustup`) and Tauri CLI:
```bash
cd desktop/src-tauri
cargo install tauri-cli --version "^2"
cargo tauri build
```

### Linux System Dependencies
```bash
sudo apt-get install -y libwebkit2gtk-4.1-dev libappindicator3-dev librsvg2-dev patchelf tesseract-ocr
```

### macOS OCR Dependency
```bash
brew install tesseract
```

### Automated Cross-Platform CI/CD
Push a version tag (e.g., `v1.0.0`) or manually dispatch `.github/workflows/release.yml` to build Windows, macOS, and Linux installers with SHA-256 checksums.
