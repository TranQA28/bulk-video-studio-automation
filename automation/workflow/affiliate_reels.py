"""
Affiliate Reels Auto — end-to-end orchestrator ("one button").

Drives the app entirely through its own IPC API (window.api.*) over CDP:

  prepare()  -> launch app, wire FFmpeg, set output folder, check whisper
  scan()     -> autoScan(input) to discover videos
  run_all()  -> for each video: randomize settings -> create 1 job -> render ->
                wait -> log. Concurrency is forced to 1 because the queue reads
                GLOBAL settings at job-run time (so per-video config must be
                injected right before each job).

Monitoring reads app.db read-only; the app remains the only writer.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from automation.config import Config
from automation.core import AppController, CdpClient, DbReader
from automation.logger import get_logger, RunLogger
from automation.randomizer.randomizer import Randomizer
from automation.randomizer.assets import AssetPicker
from automation.randomizer.speed_policy import SpeedPolicy

_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}

_DONE = {"completed", "failed", "canceled"}

# Full ProductInfo with all 9 string fields present — the app's copy generator
# calls `.trim()` on each, so missing keys (an empty {}) crash the pipeline.
def empty_product() -> dict[str, str]:
    return {
        "affiliateLink": "", "name": "", "price": "", "salePrice": "",
        "commission": "", "category": "", "highlights": "", "desiredCta": "", "audience": "",
    }


@dataclass
class VideoResult:
    input_path: str
    status: str
    output_path: str | None
    score: Any
    style: str
    speed: float
    whisper: str
    error: str | None = None


@dataclass
class AffiliateReelsOrchestrator:
    cfg: Config
    logger: Any = None
    controller: AppController | None = field(default=None, init=False)
    client: CdpClient | None = field(default=None, init=False)
    db: DbReader | None = field(default=None, init=False)
    music_mode: str = field(default="library", init=False)

    def __post_init__(self) -> None:
        if self.logger is None:
            self.logger = get_logger(log_dir=self.cfg.log_dir)
        self.db = DbReader(self.cfg.db_path)
        self._stop = False

    def request_stop(self) -> None:
        """Ask the run to stop after the current video (and cancel in-app jobs)."""
        self._stop = True
        try:
            if self.client:
                self.client.call_api("autoCancelAll")
        except Exception:
            pass

    # ------------------------------------------------------------- prepare
    def prepare(self, backup: bool = True) -> None:
        self.cfg.ensure_dirs()
        if backup:
            dest = self.db.backup(self.cfg.backup_root)
            self.logger.info(f"Backup app.db -> {dest}")
        isolated = bool(self.cfg.user_data_dir)
        self.controller = AppController(
            exe_path=self.cfg.exe_path,
            debug_port=self.cfg.debug_port,
            window_title=self.cfg.window_title,
            process_name=self.cfg.process_name,
            startup_timeout=self.cfg.startup_timeout,
            user_data_dir=self.cfg.user_data_dir,
            logger=self.logger,
        )
        # On an isolated profile we must NOT kill the real (possibly elevated) app.
        self.client = self.controller.launch(fresh=not isolated)
        self.logger.info(f"Đã kết nối — window.api: {self.client.api_method_count()} method")
        # Bind the monitor to the ACTUAL db of the running profile.
        try:
            paths = self.client.call_api("getPaths") or {}
            if paths.get("dbPath"):
                self.db = DbReader(paths["dbPath"])
                self.logger.info(f"Giám sát DB: {paths['dbPath']}")
        except Exception as e:
            self.logger.warning(f"Không lấy được dbPath, dùng mặc định: {e}")
        self._wire_ffmpeg()
        self._set_output_folder()
        self._setup_music()
        self._check_whisper()

    def _wire_ffmpeg(self) -> None:
        cur = self.client.call_api("getSettings") or {}
        patch: dict[str, Any] = {}
        if not cur.get("ffmpegPath") and Path(self.cfg.ffmpeg_path).exists():
            patch["ffmpegPath"] = self.cfg.ffmpeg_path
        if not cur.get("ffprobePath") and Path(self.cfg.ffprobe_path).exists():
            patch["ffprobePath"] = self.cfg.ffprobe_path
        if patch:
            self.client.call_api("saveSettings", patch)
            self.logger.info(f"Đã cấu hình FFmpeg: {list(patch.keys())}")
        chk = self.client.call_api("checkFfmpeg") or {}
        if not (chk.get("ffmpeg") and chk.get("ffprobe")):
            self.logger.warning(f"FFmpeg chưa sẵn sàng: {chk} — render có thể lỗi.")
        else:
            self.logger.info("FFmpeg OK ✅")

    def _set_output_folder(self) -> None:
        out = str(Path(self.cfg.output_folder))
        Path(out).mkdir(parents=True, exist_ok=True)
        self.client.call_api("autoSaveSettings", {"outputFolder": out})
        self.logger.info(f"Output folder: {out}")

    def _setup_music(self) -> None:
        """Decide music source: a folder (pickTrack) or the imported library."""
        folder = (self.cfg.music_folder or "").strip()
        has_folder_audio = bool(folder) and Path(folder).is_dir() and any(
            f.suffix.lower() in _AUDIO_EXTS for f in Path(folder).iterdir() if f.is_file()
        )
        if has_folder_audio:
            self.music_mode = "folder"
            # folder mode: pipeline picks per video from the folder (autoSelectMusic off)
            self.client.call_api("autoSaveSettings", {"musicFolder": folder, "autoSelectMusic": False})
            n = sum(1 for f in Path(folder).iterdir() if f.is_file() and f.suffix.lower() in _AUDIO_EXTS)
            self.logger.info(f"Nhạc: chế độ folder ({n} bài) — {folder}")
        elif self._music_enabled():
            self.music_mode = "library"
            self.logger.info("Nhạc: chế độ thư viện (Music Library)")
        else:
            self.music_mode = "off"
            self.logger.info("Nhạc: TẮT (không có folder nhạc & thư viện rỗng)")

    def _check_whisper(self) -> None:
        try:
            env = self.client.call_api("autoCheckWhisper") or {}
            ok = env.get("python") and env.get("fasterWhisper")
            (self.logger.info if ok else self.logger.warning)(f"Whisper env: {env}")
        except Exception as e:  # non-fatal
            self.logger.warning(f"Không kiểm tra được whisper: {e}")

    # --------------------------------------------------------------- scan
    def scan(self, folder: str | None = None) -> list[str]:
        folder = folder or self.cfg.input_folder
        paths = self.client.call_api("autoScan", folder) or []
        self.logger.info(f"Quét '{folder}': {len(paths)} video")
        return paths

    # ------------------------------------------------------------- run all
    def run_all(
        self,
        videos: list[str] | None = None,
        product: dict | None = None,
        seed: int | None = None,
        clear_finished: bool = True,
    ) -> list[VideoResult]:
        if videos is None:
            videos = self.scan()
        if not videos:
            self.logger.warning("Không có video để xử lý.")
            return []
        if clear_finished:
            try:
                self.client.call_api("autoClear")
            except Exception:
                pass

        self.client.call_api("autoSetConcurrency", 1)  # per-video settings need serial run
        rnd = Randomizer(
            seed=seed,
            music_enabled=(self.music_mode != "off"),
            music_mode=self.music_mode,
        )
        rnd.assets = AssetPicker(
            rnd._rng,
            logo_folder=self.cfg.logo_folder,
            intro_folder=self.cfg.intro_folder,
            outro_folder=self.cfg.outro_folder,
            logo_prob=self.cfg.logo_prob,
            intro_prob=self.cfg.intro_prob,
            outro_prob=self.cfg.outro_prob,
        )
        self.logger.info(f"Assets: {rnd.assets.summary()} | music_mode={self.music_mode}")
        speed_policy = SpeedPolicy(
            ffmpeg_path=self.cfg.ffmpeg_path,
            ffprobe_path=self.cfg.ffprobe_path,
            mode=self.cfg.speed_mode,
            fast_markers=list(self.cfg.fast_markers),
            scene_threshold=self.cfg.scene_threshold,
            fast_cuts_per_sec=self.cfg.fast_cuts_per_sec,
            sample_seconds=self.cfg.speed_sample_seconds,
            logger=self.logger,
        )
        run_log = RunLogger(self.cfg.log_dir)
        results: list[VideoResult] = []

        for i, video in enumerate(videos, 1):
            if self._stop:
                self.logger.info("Đã dừng theo yêu cầu — bỏ qua các video còn lại.")
                break
            sd = speed_policy.decide(video)
            if speed_policy.has_existing_subtitles(video):
                self.logger.info(f"    (video đã có phụ đề sẵn → app tự bỏ qua, không chồng chữ)")
            profile = rnd.next_profile(source_is_fast=sd.is_fast)
            if sd.is_fast:
                self.logger.info(f"    Speed: video đã tua ({sd.reason}) → chỉnh chậm {profile.speed}")
            payload = dict(profile.settings)
            payload["outputFolder"] = str(Path(self.cfg.output_folder))
            payload["workerCount"] = 1
            self.client.call_api("autoSaveSettings", payload)

            assets_note = " ".join(
                f"{k}={Path(payload[k]).name}" for k in ("logoPath", "introPath", "outroPath") if payload.get(k)
            ) or "no-assets"
            self.logger.info(
                f"[{i}/{len(videos)}] {Path(video).name} | style={profile.style_name} "
                f"speed={profile.speed} whisper={payload['whisperModel']} preset={payload['subtitlePreset']} "
                f"| {assets_note}"
            )
            prod = {**empty_product(), **(product or {})}
            created = self.client.call_api("autoCreateJobs", [video], prod) or {}
            if not created.get("created"):
                self.logger.warning(f"  Bỏ qua (đã có trong hàng đợi hoặc file lỗi): {created}")
                continue
            self.client.call_api("autoStart")
            res = self._wait_for_video(video)
            results.append(
                VideoResult(
                    input_path=video, status=res["status"], output_path=res.get("output_path"),
                    score=res.get("score"), style=profile.style_name, speed=profile.speed,
                    whisper=payload["whisperModel"], error=res.get("error_message"),
                )
            )
            run_log.log_video(
                video=Path(video).name, music=self.music_mode, subtitle=payload["subtitlePreset"],
                speed=profile.speed, worker=1, whisper=payload["whisperModel"], preset=profile.style_name,
                status=res["status"], output=res.get("output_path") or "",
                note=(res.get("error_message") or "") + (f" [{assets_note}]" if assets_note != "no-assets" else ""),
            )

        self._retry_failed_once(videos, results, run_log)
        ok = sum(1 for r in results if r.status == "completed")
        self.logger.info(f"HOÀN TẤT: {ok}/{len(results)} thành công. Log: {run_log.path}")
        return results

    def _music_enabled(self) -> bool:
        """Ask the app (it owns the DB) how many music tracks are enabled."""
        try:
            dash = self.client.call_api("musicDashboard") or {}
            return int(dash.get("enabled", 0)) > 0
        except Exception:
            return False

    def _find_job(self, input_path: str) -> dict[str, Any] | None:
        """Find the job for a given source via the app API (live, authoritative)."""
        jobs = self.client.call_api("autoJobs", {"limit": 200}) or []
        for j in jobs:
            if j.get("input_path") == input_path:
                return j
        return None

    def _wait_for_video(self, input_path: str) -> dict[str, Any]:
        deadline = time.time() + self.cfg.job_timeout
        last_pct = -1
        while time.time() < deadline:
            row = self._find_job(input_path)
            if row:
                if row.get("progress") != last_pct:
                    last_pct = row.get("progress")
                    self.logger.info(f"    {last_pct:>3}% {row.get('current_step') or ''}")
                if row.get("status") in _DONE:
                    return row
            time.sleep(2.0)
        return {"status": "failed", "error_message": "timeout", "output_path": None, "score": None}

    def _retry_failed_once(self, videos, results, run_log) -> None:
        failed = [r for r in results if r.status == "failed"]
        if not failed:
            return
        self.logger.info(f"Thử lại {len(failed)} video lỗi…")
        self.client.call_api("autoRetryAllFailed")
        for r in failed:
            res = self._wait_for_video(r.input_path)
            r.status = res["status"]
            r.output_path = res.get("output_path")
            r.error = res.get("error_message")
            run_log.log_video(
                video=Path(r.input_path).name, speed=r.speed, worker=1, whisper=r.whisper,
                preset=r.style, status=res["status"] + "(retry)",
                output=res.get("output_path") or "", note=res.get("error_message") or "",
            )

    # ------------------------------------------------------------- close
    def close(self) -> None:
        if self.controller:
            self.controller.close()

    def __enter__(self) -> "AffiliateReelsOrchestrator":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
