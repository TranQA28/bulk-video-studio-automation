"""
Per-video speed policy.

Decides whether a source video is *already sped-up* so the randomizer applies the
right speed range (per spec):
  - normal source       -> 1.00 .. 1.50
  - already-fast source  -> 0.95 .. 1.00  (slow back toward normal)

Detection (configurable via `speed_mode`):
  - "marker"    : filename token (e.g. "tua", "fast", "x2") or an `_fast` subfolder.
                  100% reliable, zero cost — recommended when you control naming.
  - "heuristic" : measure scene-cut rate with FFmpeg over the first N seconds;
                  a high cut rate implies a fast-edited / sped-up clip.
  - "auto"      : marker first, then heuristic (default).
  - "off"       : always treat as normal.

Also exposes existing-subtitle detection (ffprobe) so we can honour
"don't add/overlay subtitles if the video already has them".
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

_FAST_FOLDER_NAMES = {"_fast", "fast", "tua", "daxua", "da_tua"}


@dataclass
class SpeedDecision:
    is_fast: bool
    reason: str
    cuts_per_sec: float | None = None


class SpeedPolicy:
    def __init__(
        self,
        ffmpeg_path: str,
        ffprobe_path: str,
        mode: str = "auto",
        fast_markers: list[str] | None = None,
        scene_threshold: float = 0.4,
        fast_cuts_per_sec: float = 0.6,
        sample_seconds: int = 20,
        logger=None,
    ) -> None:
        self.ffmpeg = ffmpeg_path
        self.ffprobe = ffprobe_path
        self.mode = mode
        self.markers = [m.lower() for m in (fast_markers or ["tua", "fast", "speedup", "x2", "2x"])]
        self.scene_threshold = scene_threshold
        self.fast_cuts_per_sec = fast_cuts_per_sec
        self.sample_seconds = sample_seconds
        self.log = logger

    # ----------------------------------------------------------- public
    def decide(self, video_path: str) -> SpeedDecision:
        if self.mode == "off":
            return SpeedDecision(False, "speed_mode=off")
        if self.mode in ("marker", "auto"):
            m = self._marker_hit(video_path)
            if m:
                return SpeedDecision(True, f"marker:{m}")
            if self.mode == "marker":
                return SpeedDecision(False, "no-marker")
        # heuristic (mode == 'heuristic' or 'auto' fallthrough)
        return self._heuristic(video_path)

    def has_existing_subtitles(self, video_path: str) -> bool:
        """True if the file carries a subtitle stream (ffprobe)."""
        try:
            out = subprocess.run(
                [self.ffprobe, "-v", "error", "-select_streams", "s",
                 "-show_entries", "stream=index", "-of", "json", video_path],
                capture_output=True, text=True, timeout=30,
            ).stdout
            return bool(json.loads(out or "{}").get("streams"))
        except Exception:
            return False

    # ----------------------------------------------------------- internals
    def _marker_hit(self, video_path: str) -> str | None:
        p = Path(video_path)
        if p.parent.name.lower() in _FAST_FOLDER_NAMES:
            return f"folder:{p.parent.name}"
        name = p.stem.lower()
        for mk in self.markers:
            if re.search(rf"(^|[_\-\. ]){re.escape(mk)}([_\-\. ]|$)", name):
                return mk
        return None

    def _heuristic(self, video_path: str) -> SpeedDecision:
        try:
            dur = self._duration(video_path)
            window = min(self.sample_seconds, dur) if dur > 0 else self.sample_seconds
            proc = subprocess.run(
                [self.ffmpeg, "-hide_banner", "-t", str(int(window)), "-i", video_path,
                 "-vf", f"select='gt(scene,{self.scene_threshold})',showinfo",
                 "-an", "-f", "null", "-"],
                capture_output=True, text=True, timeout=120,
            )
            cuts = proc.stderr.count("pts_time:")
            rate = cuts / window if window > 0 else 0.0
            is_fast = rate >= self.fast_cuts_per_sec
            return SpeedDecision(is_fast, f"heuristic rate={rate:.2f}/s thr={self.fast_cuts_per_sec}", rate)
        except Exception as e:
            if self.log:
                self.log.warning(f"SpeedPolicy heuristic lỗi ({e}) → coi như bình thường")
            return SpeedDecision(False, "heuristic-error")

    def _duration(self, video_path: str) -> float:
        try:
            out = subprocess.run(
                [self.ffprobe, "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=nw=1:nk=1", video_path],
                capture_output=True, text=True, timeout=30,
            ).stdout.strip()
            return float(out)
        except Exception:
            return 0.0
