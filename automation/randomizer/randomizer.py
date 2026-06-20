"""
Per-video randomizer.

Generates a randomized *partial* AutoAffiliateSettings for each video so every
output differs. Values are restricted to what the app actually accepts (verified
from the app's TypeScript types) and the burned look is driven by `subtitlePreset`.

Anti-repeat: never emits the same (preset, position, music_mode, whisper, speed-
bucket) signature twice in a row.

Speed rule (per spec):
  - source NORMAL      -> 1.00 .. 1.50
  - source ALREADY-FAST-> 0.95 .. 1.00
The caller passes `source_is_fast` per video (default False).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .assets import AssetPicker

# --- valid value sets (from app types) -------------------------------------
WHISPER_MODELS = ["tiny", "base", "small", "medium", "large-v3"]
WHISPER_COMPUTE = ["float16", "int8_float16", "int8"]
SUBTITLE_PRESETS = ["clean", "minimal", "modern", "luxury", "review"]
SUBTITLE_POSITIONS = ["top", "bottom"]  # spec: Top/Bottom (auto/middle excluded)
MUSIC_MODES = ["shuffle", "roundrobin", "leastused"]
RHYTHM_LEVELS = ["light", "medium", "strong"]
ENHANCE_MODES = ["fast", "balanced", "ai"]
WORKER_CHOICES = [1, 2, 4, 6, 8]

# Spec's 5 named subtitle styles mapped onto what the app honors.
# "no subtitle" is NOT a per-job setting the auto pipeline exposes (it always
# burns when whisper is available); we surface that limitation rather than fake it.
SUBTITLE_STYLE_MAP = {
    "white_black_outline": {"preset": "modern", "fontColor": "#FFFFFF", "outlineColor": "#000000", "outlineWidth": 3},
    "black_white_bg": {"preset": "review", "fontColor": "#111111", "outlineColor": "#FFFFFF", "outlineWidth": 4},
    "white_rounded_outline": {"preset": "clean", "fontColor": "#FFFFFF", "outlineColor": "#000000", "outlineWidth": 2},
    "professional": {"preset": "luxury", "fontColor": "#FFFFFF", "outlineColor": "#000000", "outlineWidth": 2},
}
SUBTITLE_STYLE_KEYS = list(SUBTITLE_STYLE_MAP.keys())


@dataclass
class RandomProfile:
    """A randomized partial-settings payload for one video + its audit signature."""
    settings: dict[str, Any]
    signature: str
    style_name: str
    speed: float


class Randomizer:
    def __init__(
        self,
        seed: int | None = None,
        music_enabled: bool = True,
        music_mode: str = "library",  # 'library' | 'folder' | 'off'
        assets: "AssetPicker | None" = None,
    ) -> None:
        self._rng = random.Random(seed)
        self._last_sig: str | None = None
        self.music_enabled = music_enabled
        self.music_mode = music_mode
        self.assets = assets

    def _round_speed(self, source_is_fast: bool) -> float:
        if source_is_fast:
            return round(self._rng.uniform(0.95, 1.00), 2)
        return round(self._rng.uniform(1.00, 1.50), 2)

    def _speed_bucket(self, speed: float) -> str:
        return f"{speed:.1f}"

    def next_profile(self, source_is_fast: bool = False, max_tries: int = 12) -> RandomProfile:
        """Build a profile whose signature differs from the previous one."""
        for _ in range(max_tries):
            style_name = self._rng.choice(SUBTITLE_STYLE_KEYS)
            style = SUBTITLE_STYLE_MAP[style_name]
            position = self._rng.choice(SUBTITLE_POSITIONS)
            music_select = self._rng.choice(MUSIC_MODES)
            whisper = self._rng.choice(WHISPER_MODELS)
            speed = self._round_speed(source_is_fast)
            zoom = self._rng.choice([1.0, 1.03, 1.05, 1.08])
            rhythm = self._rng.choice(RHYTHM_LEVELS)
            enhance = self._rng.choice(ENHANCE_MODES)
            smart_rhythm = self._rng.random() < 0.75  # "Smart Beat"
            random_aff = self._rng.random() < 0.7

            # logo/intro/outro per video (empty string = skip)
            logo = intro = outro = ""
            if self.assets is not None:
                logo = self.assets.pick("logo")
                intro = self.assets.pick("intro")
                outro = self.assets.pick("outro")

            # music toggle by mode
            auto_select = self.music_enabled and self.music_mode == "library"

            sig = "|".join([style["preset"], position, music_select, whisper,
                            self._speed_bucket(speed), str(zoom), rhythm,
                            Path(logo).name, Path(intro).name, Path(outro).name])
            if sig == self._last_sig:
                continue
            self._last_sig = sig

            settings: dict[str, Any] = {
                "logoPath": logo,
                "introPath": intro,
                "outroPath": outro,
                "speed": speed,
                "zoom": zoom,
                "subtitlePreset": style["preset"],
                "subtitlePosition": position,
                "subtitleStyle": {
                    "fontName": self._rng.choice(["Arial", "Be Vietnam Pro", "Montserrat", "Roboto"]),
                    "fontSize": self._rng.choice([26, 28, 30, 32]),
                    "fontColor": style["fontColor"],
                    "outlineColor": style["outlineColor"],
                    "outlineWidth": style["outlineWidth"],
                    "position": position if position in ("top", "bottom") else "bottom",
                },
                "musicSelectMode": music_select,
                "autoSelectMusic": auto_select,
                "musicVolume": round(self._rng.uniform(0.06, 0.14), 2),
                "whisperModel": whisper,
                "whisperCompute": self._rng.choice(WHISPER_COMPUTE),
                "smartRhythm": smart_rhythm,
                "rhythmLevel": rhythm,
                "randomAffiliate": random_aff,
                "randomAffiliateLevel": self._rng.choice(RHYTHM_LEVELS),
                "enhanceMode": enhance,
                "autoVisualOptimize": True,   # spec: Auto Color always ON
                "highlightKeywords": self._rng.random() < 0.8,
            }
            return RandomProfile(settings=settings, signature=sig, style_name=style_name, speed=speed)

        # fallback: accept whatever was last built (extremely unlikely)
        return RandomProfile(settings=settings, signature=sig, style_name=style_name, speed=speed)
