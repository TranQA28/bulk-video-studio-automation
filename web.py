"""
Web mode — chạy server cục bộ, mở dashboard trong trình duyệt.

    python web.py            # mở http://127.0.0.1:8787

Render vẫn chạy trên máy này (cần Bulk Video Studio + FFmpeg).
"""
from __future__ import annotations

import sys
import threading
import webbrowser

import uvicorn

from automation.config import Config
from automation.server import app

HOST = "127.0.0.1"
PORT = 8787


def main(open_browser: bool = True) -> None:
    Config.load().ensure_dirs()
    url = f"http://{HOST}:{PORT}"
    print(f"\n  Bulk Video Studio Automation — Web\n  → {url}\n  (Ctrl+C để dừng)\n")
    if open_browser and "--no-browser" not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
