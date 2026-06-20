"""
Asset picker for logo / intro / outro randomization.

Scans configured folders for valid files and picks one per video (or none, by a
per-category probability) with anti-repeat so the same asset isn't used twice in
a row. Returns absolute paths that the app applies via logoPath/introPath/outroPath.

Empty/missing folders are a safe no-op (returns '' -> the app skips that asset).
"""
from __future__ import annotations

import random
from pathlib import Path

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm"}


def _scan(folder: str, exts: set[str]) -> list[str]:
    if not folder:
        return []
    p = Path(folder)
    if not p.is_dir():
        return []
    return sorted(str(f) for f in p.iterdir() if f.is_file() and f.suffix.lower() in exts)


class AssetPicker:
    def __init__(
        self,
        rng: random.Random,
        logo_folder: str = "",
        intro_folder: str = "",
        outro_folder: str = "",
        logo_prob: float = 0.7,
        intro_prob: float = 0.4,
        outro_prob: float = 0.4,
    ) -> None:
        self._rng = rng
        self.logos = _scan(logo_folder, IMAGE_EXTS)
        self.intros = _scan(intro_folder, VIDEO_EXTS)
        self.outros = _scan(outro_folder, VIDEO_EXTS)
        self.probs = {"logo": logo_prob, "intro": intro_prob, "outro": outro_prob}
        self._pools = {"logo": self.logos, "intro": self.intros, "outro": self.outros}
        self._last: dict[str, str] = {}

    def summary(self) -> str:
        return f"logos={len(self.logos)} intros={len(self.intros)} outros={len(self.outros)}"

    def pick(self, kind: str) -> str:
        """Return an asset path for 'logo'|'intro'|'outro', or '' (skip)."""
        pool = self._pools.get(kind, [])
        if not pool:
            return ""
        if self._rng.random() > self.probs.get(kind, 1.0):
            return ""  # intentionally no asset this time
        if len(pool) == 1:
            choice = pool[0]
        else:
            choice = self._rng.choice(pool)
            # anti-repeat: avoid same as last time
            for _ in range(4):
                if choice != self._last.get(kind):
                    break
                choice = self._rng.choice(pool)
        self._last[kind] = choice
        return choice
