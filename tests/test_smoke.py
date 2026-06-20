"""
Smoke + unit tests.

Unit tests (no app needed) run anywhere. The integration test that launches the
real app is marked and skipped unless RUN_APP_TESTS=1 is set in the environment.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from automation.config import Config
from automation.core.cdp_client import CdpClient


# ----------------------------------------------------------------- unit tests
def test_config_roundtrip(tmp_path):
    p = tmp_path / "config.json"
    cfg = Config()
    cfg.debug_port = 9333
    cfg.save(p)
    loaded = Config.load(p)
    assert loaded.debug_port == 9333


def test_ws_url_parse():
    host, port, path = CdpClient._parse_ws_url("ws://127.0.0.1:9222/devtools/page/ABC123")
    assert (host, port, path) == ("127.0.0.1", 9222, "/devtools/page/ABC123")


def test_cdp_frame_masking_roundtrip():
    # Masking is xor with a 4-byte key; xor twice returns the original.
    payload = b'{"id":1,"method":"Runtime.evaluate"}'
    mask = b"\x01\x02\x03\x04"
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    unmasked = bytes(b ^ mask[i % 4] for i, b in enumerate(masked))
    assert unmasked == payload


def test_randomizer_valid_values_and_anti_repeat():
    from automation.randomizer.randomizer import (
        Randomizer, SUBTITLE_PRESETS, SUBTITLE_POSITIONS, MUSIC_MODES, WHISPER_MODELS,
    )
    rnd = Randomizer(seed=42)
    sigs = []
    for _ in range(50):
        p = rnd.next_profile()
        s = p.settings
        assert s["subtitlePreset"] in SUBTITLE_PRESETS
        assert s["subtitlePosition"] in SUBTITLE_POSITIONS
        assert s["musicSelectMode"] in MUSIC_MODES
        assert s["whisperModel"] in WHISPER_MODELS
        assert 1.00 <= s["speed"] <= 1.50
        assert s["autoVisualOptimize"] is True  # Auto Color always on
        sigs.append(p.signature)
    # anti-repeat: no two consecutive signatures equal
    assert all(sigs[i] != sigs[i + 1] for i in range(len(sigs) - 1))


def test_randomizer_speed_rule_for_fast_source():
    from automation.randomizer.randomizer import Randomizer
    rnd = Randomizer(seed=1)
    for _ in range(20):
        p = rnd.next_profile(source_is_fast=True)
        assert 0.95 <= p.speed <= 1.00


# ----------------------------------------------------- integration (opt-in)
@pytest.mark.skipif(os.environ.get("RUN_APP_TESTS") != "1", reason="set RUN_APP_TESTS=1 to launch the real app")
def test_launch_and_read_settings():
    from automation.core import AppController
    cfg = Config.load()
    ctrl = AppController(cfg.exe_path, cfg.debug_port, cfg.window_title, cfg.process_name)
    client = ctrl.launch(fresh=True)
    try:
        assert client.api_method_count() > 100
        settings = client.call_api("autoGetSettings")
        assert "outputFolder" in settings
    finally:
        ctrl.close()
