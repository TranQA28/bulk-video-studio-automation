"""
FastAPI backend for Bulk Video Studio Automation.

Serves the web dashboard and a small REST API that drives the existing
`automation` package. The same app powers both run modes:
  - web:     `python web.py`      -> open http://localhost:8787 in a browser
  - desktop: `python desktop.py`  -> a native window (pywebview) around this app

The actual render runs locally (the app + FFmpeg are local), so this server must
run on the machine that has Bulk Video Studio installed.
"""
from __future__ import annotations

import logging
import re
import sys
import threading
from collections import deque
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from automation.config import Config
from automation.workflow import AffiliateReelsOrchestrator

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def _resource(rel: str) -> Path:
    """Resolve a bundled resource path (works under PyInstaller too)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / rel
    return Path(__file__).resolve().parent / rel


STATIC_DIR = _resource("static")


# --------------------------------------------------------------------------- #
#  Run controller — owns a single background run + live state for the UI
# --------------------------------------------------------------------------- #
class _UiLogHandler(logging.Handler):
    def __init__(self, controller: "RunController") -> None:
        super().__init__()
        self.controller = controller
        self.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.controller._on_log(record)
        except Exception:
            pass


class RunController:
    _PCT = re.compile(r"^\s*(\d{1,3})%\s+(.*)$")
    _IDX = re.compile(r"^\[(\d+)/(\d+)\]\s+(.+?)\s+\|")

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.orch: AffiliateReelsOrchestrator | None = None
        self.reset()

    def reset(self) -> None:
        self.status = "idle"            # idle|preparing|running|done|error|stopped
        self.message = ""
        self.log: deque[str] = deque(maxlen=600)
        self.results: list[dict[str, Any]] = []
        self.cur_index = 0
        self.cur_total = 0
        self.cur_video = ""
        self.cur_pct = 0

    # ---------------------------------------------------------------- state
    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "status": self.status,
                "message": self.message,
                "progress": {
                    "index": self.cur_index, "total": self.cur_total,
                    "video": self.cur_video, "pct": self.cur_pct,
                },
                "log": list(self.log),
                "results": list(self.results),
                "running": self.status in ("preparing", "running"),
            }

    def _on_log(self, record: logging.LogRecord) -> None:
        msg = record.getMessage()
        with self.lock:
            self.log.append(f"{logging.Formatter('%(asctime)s', '%H:%M:%S').formatTime(record)}  {msg}")
            m = self._IDX.search(msg)
            if m:
                self.cur_index, self.cur_total, self.cur_video = int(m.group(1)), int(m.group(2)), m.group(3)
                self.cur_pct = 0
            m2 = self._PCT.match(msg)
            if m2:
                self.cur_pct = int(m2.group(1))

    # ------------------------------------------------------------------ run
    def start(self, test_mode: bool = False, input_dir: str | None = None) -> dict[str, Any]:
        with self.lock:
            if self.status in ("preparing", "running"):
                return {"ok": False, "error": "Đang chạy rồi."}
            self.reset()
            self.status = "preparing"
            self.message = "Đang khởi động…"
        self.thread = threading.Thread(target=self._run, args=(test_mode, input_dir), daemon=True)
        self.thread.start()
        return {"ok": True}

    def _run(self, test_mode: bool, input_dir: str | None) -> None:
        cfg = Config.load()
        if test_mode:
            cfg.user_data_dir = str(Path(cfg.backup_root).parent / "_test_profile")
            cfg.debug_port = 9233
        logger = logging.getLogger("bulkauto")
        handler = _UiLogHandler(self)
        logger.addHandler(handler)
        orch = AffiliateReelsOrchestrator(cfg, logger=logger)
        self.orch = orch
        try:
            orch.prepare(backup=True)
            with self.lock:
                self.status = "running"
            videos = orch.scan(input_dir or cfg.input_folder)
            results = orch.run_all(videos)
            with self.lock:
                self.results = [
                    {"video": Path(r.input_path).name, "status": r.status,
                     "output": r.output_path or "", "style": r.style, "speed": r.speed,
                     "whisper": r.whisper, "error": r.error or ""}
                    for r in results
                ]
                self.status = "stopped" if orch._stop else "done"
                ok = sum(1 for r in results if r.status == "completed")
                self.message = f"Hoàn tất: {ok}/{len(results)} thành công"
        except Exception as e:
            with self.lock:
                self.status = "error"
                self.message = f"Lỗi: {e}"
                self.log.append(f"[ERROR] {e}")
        finally:
            try:
                orch.close()
            except Exception:
                pass
            logger.removeHandler(handler)
            self.orch = None

    def stop(self) -> dict[str, Any]:
        o = self.orch
        if o is not None:
            o.request_stop()
            with self.lock:
                self.message = "Đang dừng…"
            return {"ok": True}
        return {"ok": False, "error": "Không có tiến trình đang chạy."}


controller = RunController()


# --------------------------------------------------------------------------- #
#  FastAPI app
# --------------------------------------------------------------------------- #
app = FastAPI(title="Bulk Video Studio Automation", version="0.6.0")

# Allow the GitHub Pages UI (or any control panel) to call this LOCAL agent.
# The agent binds to 127.0.0.1 only, so it is reachable solely from this machine
# (or via a tunnel the user sets up explicitly).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_COERCE_LIST = {"fast_markers"}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config")
def get_config() -> dict[str, Any]:
    return asdict(Config.load())


@app.post("/api/config")
def save_config(patch: dict[str, Any] = Body(...)) -> dict[str, Any]:
    cfg = Config.load()
    for k, v in patch.items():
        if not hasattr(cfg, k):
            continue
        cur = getattr(cfg, k)
        try:
            if k in _COERCE_LIST:
                v = [s.strip() for s in (v.split(",") if isinstance(v, str) else v) if str(s).strip()]
            elif isinstance(cur, bool):
                v = bool(v)
            elif isinstance(cur, int) and not isinstance(cur, bool):
                v = int(v)
            elif isinstance(cur, float):
                v = float(v)
        except (TypeError, ValueError):
            continue
        setattr(cfg, k, v)
    cfg.save()
    return {"ok": True, "config": asdict(cfg)}


@app.get("/api/scan")
def scan(input: str | None = None) -> dict[str, Any]:
    cfg = Config.load()
    folder = Path(input or cfg.input_folder)
    if not folder.is_dir():
        return {"folder": str(folder), "count": 0, "videos": [], "error": "Thư mục không tồn tại"}
    vids = sorted(f.name for f in folder.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXTS)
    return {"folder": str(folder), "count": len(vids), "videos": vids}


@app.post("/api/run")
def run(body: dict[str, Any] = Body(default={})) -> dict[str, Any]:
    return controller.start(test_mode=bool(body.get("test_mode")), input_dir=body.get("input_dir"))


@app.post("/api/stop")
def stop() -> dict[str, Any]:
    return controller.stop()


@app.get("/api/status")
def status() -> JSONResponse:
    return JSONResponse(controller.snapshot())


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


# static assets (css/js) under /static
if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
