"""
Download engine — kéo video từ URL (đa nền tảng) bằng yt-dlp vào thư mục Input.

Hỗ trợ YouTube/TikTok/Facebook/Instagram… và link file trực tiếp (.mp4). Cần FFmpeg
để ghép luồng (đã trỏ tới ffmpeg bundled).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import yt_dlp


@dataclass
class DownloadResult:
    url: str
    status: str          # 'completed' | 'failed'
    file: str = ""
    title: str = ""
    error: str = ""


def download_videos(
    urls: list[str],
    dest_dir: str,
    ffmpeg_dir: str = "",
    on_progress: Callable[[int, str], None] | None = None,
    on_log: Callable[[str], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> list[DownloadResult]:
    Path(dest_dir).mkdir(parents=True, exist_ok=True)
    results: list[DownloadResult] = []

    def log(msg: str) -> None:
        if on_log:
            on_log(msg)

    for i, url in enumerate(urls, 1):
        if should_stop and should_stop():
            log("Đã dừng tải theo yêu cầu.")
            break
        log(f"[{i}/{len(urls)}] Tải: {url}")
        captured: dict[str, str] = {"file": "", "title": ""}

        def hook(d: dict) -> None:
            if should_stop and should_stop():
                raise yt_dlp.utils.DownloadError("stopped")
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                done = d.get("downloaded_bytes") or 0
                pct = int(done * 100 / total) if total else 0
                if on_progress:
                    on_progress(pct, f"[{i}/{len(urls)}] {pct}%")
            elif d.get("status") == "finished":
                captured["file"] = d.get("filename", "")

        opts = {
            "outtmpl": str(Path(dest_dir) / "%(title).80B [%(id)s].%(ext)s"),
            "format": "mp4/bestvideo*+bestaudio/best",
            "merge_output_format": "mp4",
            "noplaylist": False,
            "ignoreerrors": False,
            "quiet": True,
            "no_warnings": True,
            "progress_hooks": [hook],
            "restrictfilenames": True,
        }
        if ffmpeg_dir:
            opts["ffmpeg_location"] = ffmpeg_dir
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                title = (info or {}).get("title", "")
                # resolve final merged file
                fpath = captured["file"]
                if info and not fpath:
                    fpath = ydl.prepare_filename(info)
                results.append(DownloadResult(url=url, status="completed", file=fpath, title=title))
                log(f"   ✓ {title}")
        except Exception as e:
            msg = str(e)[:300]
            results.append(DownloadResult(url=url, status="failed", error=msg))
            log(f"   ✗ Lỗi: {msg}")
    return results
