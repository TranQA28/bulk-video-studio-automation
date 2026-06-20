"""
Đóng gói phần mềm desktop thành 1 file: dist\\BulkAutoStudio.exe

    python build_exe.py

Yêu cầu: pip install pyinstaller (đã có trong requirements-dev).
Sau khi build, double-click BulkAutoStudio.exe để chạy (không cần Python).
"""
from __future__ import annotations

from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "automation" / "server" / "static"


def main() -> None:
    PyInstaller.__main__.run([
        str(ROOT / "desktop.py"),
        "--name=BulkAutoStudio",
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        f"--add-data={STATIC};static",
        f"--paths={ROOT}",
        "--collect-submodules=uvicorn",
        "--collect-all=webview",
        "--collect-all=yt_dlp",
        "--hidden-import=clr",
        "--hidden-import=automation",
        "--hidden-import=uvicorn.lifespan.on",
        "--hidden-import=uvicorn.loops.auto",
        "--hidden-import=uvicorn.protocols.http.auto",
        "--hidden-import=uvicorn.protocols.http.h11_impl",
        "--hidden-import=uvicorn.protocols.websockets.auto",
        "--hidden-import=anyio._backends._asyncio",
        f"--distpath={ROOT / 'dist'}",
        f"--workpath={ROOT / 'build'}",
        f"--specpath={ROOT}",
    ])


if __name__ == "__main__":
    main()
