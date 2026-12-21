"""Cross-platform helper to build the FastAPI backend sidecar with PyInstaller."""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "desktop" / "configuration" / "backend.spec"
BIN_DIR = ROOT / "desktop" / "src-tauri" / "binaries"


def get_target_triple() -> str:
    machine = platform.machine().lower()
    if sys.platform == "win32":
        arch = "aarch64" if "arm" in machine else "x86_64"
        return f"{arch}-pc-windows-msvc"
    if sys.platform == "darwin":
        arch = "aarch64" if "arm" in machine else "x86_64"
        return f"{arch}-apple-darwin"
    arch = "aarch64" if "arm" in machine or "aarch64" in machine else "x86_64"
    return f"{arch}-unknown-linux-gnu"


def main() -> None:
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        "--distpath",
        str(ROOT / "build" / "backend-dist"),
        "--workpath",
        str(ROOT / "build" / "backend-work"),
        str(SPEC),
    ]
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd)

    ext = ".exe" if sys.platform == "win32" else ""
    built = ROOT / "build" / "backend-dist" / f"gstrecon-backend{ext}"
    triple = get_target_triple()
    target = BIN_DIR / f"gstrecon-backend-{triple}{ext}"
    shutil.copy2(built, target)
    print(f"Copied Tauri sidecar binary to {target}")


if __name__ == "__main__":
    main()
