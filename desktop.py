"""
Desktop mode — phần mềm có cửa sổ riêng (pywebview) bao quanh web app.

    python desktop.py

Khi đóng gói bằng PyInstaller (xem build_exe.py) → 1 file BulkAutoStudio.exe,
double-click là chạy, không cần cài Python.
"""
from __future__ import annotations

import threading
import time
import urllib.request

import uvicorn
import webview

from automation.config import Config
from automation.server import app

HOST = "127.0.0.1"
PORT = 8787


def _serve() -> None:
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


def _wait_until_up(timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://{HOST}:{PORT}/api/health", timeout=1)
            return True
        except Exception:
            time.sleep(0.2)
    return False


def main() -> None:
    Config.load().ensure_dirs()
    threading.Thread(target=_serve, daemon=True).start()
    _wait_until_up()
    webview.create_window(
        "Bulk Video Studio — Tự động hóa",
        f"http://{HOST}:{PORT}",
        width=1320,
        height=880,
        min_size=(980, 680),
    )
    webview.start()


if __name__ == "__main__":
    main()
