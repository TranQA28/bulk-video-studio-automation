"""
Bulk Video Studio Automation — CLI entry point.

Usage:
    python run.py smoke              # launch app, connect via CDP, read settings
    python run.py status             # read-only: queue counts + recent jobs from app.db
    python run.py backup             # backup app.db before any change
    python run.py run [--input DIR]  # full Affiliate Reels Auto: scan->randomize->render
    python run.py randdemo           # print 3 random per-video profiles (no app)
"""
from __future__ import annotations

import argparse
import json
import sys

from automation.config import Config
from automation.core import AppController, DbReader
from automation.logger import get_logger


def cmd_smoke(cfg: Config, log) -> int:
    cfg.ensure_dirs()
    log.info("== SMOKE TEST: lifecycle + CDP + window.api ==")
    controller = AppController(
        exe_path=cfg.exe_path,
        debug_port=cfg.debug_port,
        window_title=cfg.window_title,
        process_name=cfg.process_name,
        startup_timeout=cfg.startup_timeout,
        logger=log,
    )
    client = controller.launch(fresh=True)
    try:
        n = client.api_method_count()
        log.info(f"window.api expose {n} methods")
        settings = client.call_api("autoGetSettings")
        log.info("autoGetSettings() OK — outputFolder=%s, whisperModel=%s, speed=%s"
                 % (settings.get("outputFolder"), settings.get("whisperModel"), settings.get("speed")))
        ff = client.call_api("checkFfmpeg")
        log.info(f"checkFfmpeg() -> {json.dumps(ff, ensure_ascii=False)[:200]}")
        log.info("SMOKE PASSED ✅")
        return 0
    finally:
        controller.close()


def cmd_status(cfg: Config, log) -> int:
    db = DbReader(cfg.db_path)
    log.info(f"videos={db.video_count()}  music_enabled={db.music_count()}")
    log.info(f"auto queue counts: {db.auto_queue_counts()}")
    for j in db.auto_jobs(limit=10):
        log.info(f"  job#{j['id']} [{j['status']}] {j['progress']}% {j['current_step'] or ''}")
    return 0


def cmd_backup(cfg: Config, log) -> int:
    cfg.ensure_dirs()
    dest = DbReader(cfg.db_path).backup(cfg.backup_root)
    log.info(f"app.db backed up -> {dest}")
    return 0


def cmd_run(cfg: Config, log, input_dir: str | None = None) -> int:
    from automation.workflow import AffiliateReelsOrchestrator
    orch = AffiliateReelsOrchestrator(cfg, logger=log)
    try:
        orch.prepare(backup=True)
        videos = orch.scan(input_dir or cfg.input_folder)
        results = orch.run_all(videos)
        ok = sum(1 for r in results if r.status == "completed")
        log.info(f"== KẾT QUẢ: {ok}/{len(results)} thành công ==")
        return 0 if ok == len(results) else 1
    finally:
        orch.close()


def cmd_randdemo(cfg: Config, log, **_) -> int:
    from automation.randomizer.randomizer import Randomizer
    rnd = Randomizer(seed=7)
    for i in range(3):
        p = rnd.next_profile()
        log.info(f"profile {i+1}: style={p.style_name} speed={p.speed} preset={p.settings['subtitlePreset']} "
                 f"pos={p.settings['subtitlePosition']} music={p.settings['musicSelectMode']} "
                 f"whisper={p.settings['whisperModel']} sig={p.signature}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bulkauto")
    parser.add_argument("command", choices=["smoke", "status", "backup", "run", "randdemo"])
    parser.add_argument("--config", default=None)
    parser.add_argument("--input", default=None, help="input folder for 'run'")
    args = parser.parse_args(argv)

    cfg = Config.load(args.config)
    log = get_logger(log_dir=cfg.log_dir)
    if args.command == "run":
        return cmd_run(cfg, log, args.input)
    if args.command == "randdemo":
        return cmd_randdemo(cfg, log)
    return {"smoke": cmd_smoke, "status": cmd_status, "backup": cmd_backup}[args.command](cfg, log)


if __name__ == "__main__":
    sys.exit(main())
