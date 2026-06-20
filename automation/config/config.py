"""Typed config loader. Reads config.json, falls back to sane defaults."""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict, field
from pathlib import Path

DEFAULT_EXE = (
    r"C:\Users\PC\Downloads\Telegram Desktop\GOI_CHUYEN_MAY_BulkVideoStudio"
    r"\GOI_CHUYEN_MAY_BulkVideoStudio\APP\release-portable"
    r"\Bulk Video Studio-win32-x64\Bulk Video Studio.exe"
)
DEFAULT_DB = r"C:\Users\PC\AppData\Roaming\bulk-video-studio\data\app.db"
_PKG = (
    r"C:\Users\PC\Downloads\Telegram Desktop\GOI_CHUYEN_MAY_BulkVideoStudio"
    r"\GOI_CHUYEN_MAY_BulkVideoStudio\CAN_CAI\ffmpeg\bin"
)
DEFAULT_FFMPEG = _PKG + r"\ffmpeg.exe"
DEFAULT_FFPROBE = _PKG + r"\ffprobe.exe"
PROJECT_ROOT = Path(r"C:\BulkAuto")


@dataclass
class Config:
    exe_path: str = DEFAULT_EXE
    db_path: str = DEFAULT_DB
    debug_port: int = 9222
    window_title: str = "Bulk Video Studio"
    process_name: str = "Bulk Video Studio.exe"
    # Output: spec requires a "Video Da Sua" folder
    output_folder: str = str(PROJECT_ROOT / "Video Da Sua")
    input_folder: str = str(PROJECT_ROOT / "Input")
    backup_root: str = str(PROJECT_ROOT / "backups")
    log_dir: str = str(PROJECT_ROOT / "logs")
    music_folder: str = ""
    logo_folder: str = ""
    intro_folder: str = ""
    outro_folder: str = ""
    # Probability (0..1) that a given asset is applied to a video (else skipped)
    logo_prob: float = 0.7
    intro_prob: float = 0.4
    outro_prob: float = 0.4
    ffmpeg_path: str = DEFAULT_FFMPEG
    ffprobe_path: str = DEFAULT_FFPROBE
    startup_timeout: float = 45.0
    job_timeout: float = 1800.0  # max seconds to wait for one video to render
    # Speed policy: detect already-sped-up videos and slow them back (0.95-1.00)
    speed_mode: str = "auto"  # 'auto' | 'marker' | 'heuristic' | 'off'
    fast_markers: list = field(default_factory=lambda: ["tua", "fast", "speedup", "x2", "2x"])
    scene_threshold: float = 0.4
    fast_cuts_per_sec: float = 0.6
    speed_sample_seconds: int = 20
    user_data_dir: str = ""  # "" = real profile; set to run on an isolated test profile

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Config":
        path = Path(path) if path else PROJECT_ROOT / "config.json"
        cfg = cls()
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            for k, v in data.items():
                if hasattr(cfg, k):
                    setattr(cfg, k, v)
        return cfg

    def save(self, path: str | Path | None = None) -> None:
        path = Path(path) if path else PROJECT_ROOT / "config.json"
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")

    def ensure_dirs(self) -> None:
        for d in (self.output_folder, self.input_folder, self.backup_root, self.log_dir):
            Path(d).mkdir(parents=True, exist_ok=True)
