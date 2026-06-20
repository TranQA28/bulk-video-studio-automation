"""Structured logging + per-run CSV result log (spec: LOGGER section)."""
from __future__ import annotations

import csv
import logging
import sys
from datetime import datetime
from pathlib import Path

_CSV_FIELDS = [
    "timestamp", "video", "music", "subtitle", "speed", "worker",
    "whisper", "preset", "hash", "duration_s", "status", "output", "note",
]


def get_logger(name: str = "bulkauto", log_dir: str | Path | None = None, level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(level)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%H:%M:%S")

    # Windows consoles default to cp1252 → Vietnamese/emoji crash the handler.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    if log_dir:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(Path(log_dir) / "run.log", encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    return logger


class RunLogger:
    """Appends one CSV row per processed video (audit trail for each render)."""

    def __init__(self, log_dir: str | Path) -> None:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.path = Path(log_dir) / f"render_{stamp}.csv"
        with self.path.open("w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=_CSV_FIELDS).writeheader()

    def log_video(self, **row) -> None:
        record = {k: "" for k in _CSV_FIELDS}
        record["timestamp"] = datetime.now().isoformat(timespec="seconds")
        record.update({k: v for k, v in row.items() if k in _CSV_FIELDS})
        with self.path.open("a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=_CSV_FIELDS).writerow(record)
