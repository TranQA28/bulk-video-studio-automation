"""
Read-only SQLite monitor + safe backup for the app's data store (app.db).

We NEVER write to app.db directly (the app holds a better-sqlite3 connection in
WAL mode). We open read-only/immutable for monitoring, and copy the DB triplet
(app.db, -wal, -shm) for backups before any automation run.
"""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


class DbReader:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def _connect_ro(self) -> sqlite3.Connection:
        uri = f"file:{self.db_path.as_posix()}?mode=ro&immutable=1"
        con = sqlite3.connect(uri, uri=True, timeout=5.0)
        con.row_factory = sqlite3.Row
        return con

    def query(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        with self._connect_ro() as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]

    # --------------------------------------------------------- monitoring
    def auto_queue_counts(self) -> dict[str, int]:
        rows = self.query("SELECT status, COUNT(*) AS n FROM auto_affiliate_jobs GROUP BY status")
        counts = {r["status"]: r["n"] for r in rows}
        counts["total"] = sum(counts.values())
        return counts

    def auto_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.query(
            "SELECT id, input_path, output_path, status, progress, current_step, "
            "score, error_message, started_at, completed_at "
            "FROM auto_affiliate_jobs ORDER BY id DESC LIMIT ?",
            (limit,),
        )

    def video_count(self) -> int:
        return self.query("SELECT COUNT(*) AS n FROM videos")[0]["n"]

    def music_count(self) -> int:
        return self.query("SELECT COUNT(*) AS n FROM music_library WHERE enabled = 1")[0]["n"]

    # ------------------------------------------------------------- backup
    def backup(self, backup_root: str | Path) -> Path:
        """Copy app.db (+ -wal/-shm) into a timestamped folder. Returns the dir."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = Path(backup_root) / f"app_db_backup_{stamp}"
        dest.mkdir(parents=True, exist_ok=True)
        for suffix in ("", "-wal", "-shm"):
            src = Path(str(self.db_path) + suffix)
            if src.exists():
                shutil.copy2(src, dest / src.name)
        return dest
