"""
Application lifecycle controller for Bulk Video Studio (Electron).

Owns the app: finds the executable, closes stray instances, relaunches with
remote debugging on the REAL user-data dir (so we drive the real app.db),
waits until the renderer is ready, and returns a connected CDP client.

Window management uses ctypes/user32 (no pywin32 dependency).
"""
from __future__ import annotations

import ctypes
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

from .cdp_client import CdpClient, CdpError, wait_for_page_target

user32 = ctypes.WinDLL("user32", use_last_error=True)


class AppController:
    def __init__(
        self,
        exe_path: str | Path,
        debug_port: int = 9222,
        window_title: str = "Bulk Video Studio",
        process_name: str = "Bulk Video Studio.exe",
        startup_timeout: float = 45.0,
        user_data_dir: str = "",
        logger=None,
    ) -> None:
        self.exe_path = Path(exe_path)
        self.debug_port = debug_port
        self.window_title = window_title
        self.process_name = process_name
        self.startup_timeout = startup_timeout
        self.user_data_dir = user_data_dir
        self.log = logger
        self._proc: subprocess.Popen | None = None
        self.client: CdpClient | None = None

    # --------------------------------------------------------------- logging
    def _info(self, msg: str) -> None:
        if self.log:
            self.log.info(msg)

    # ------------------------------------------------------------- processes
    def is_running(self) -> bool:
        out = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {self.process_name}", "/NH"],
            capture_output=True, text=True,
        ).stdout
        return self.process_name.lower() in out.lower()

    def kill_existing(self) -> None:
        if self.is_running():
            self._info(f"Đóng instance đang chạy: {self.process_name}")
            subprocess.run(
                ["taskkill", "/IM", self.process_name, "/F", "/T"],
                capture_output=True, text=True,
            )
            time.sleep(2.0)

    # ---------------------------------------------------------------- launch
    def launch(self, fresh: bool = True) -> CdpClient:
        """Relaunch the app with remote debugging and connect via CDP."""
        if not self.exe_path.exists():
            raise FileNotFoundError(f"Không tìm thấy exe: {self.exe_path}")
        if fresh:
            self.kill_existing()
        self._info(f"Khởi chạy app với remote-debugging-port={self.debug_port}")
        # Default (no --user-data-dir) => REAL Roaming/bulk-video-studio profile.
        # Set user_data_dir to run on an isolated profile (e.g. for a safe test).
        cmd = [str(self.exe_path), f"--remote-debugging-port={self.debug_port}"]
        if self.user_data_dir:
            Path(self.user_data_dir).mkdir(parents=True, exist_ok=True)
            cmd.append(f"--user-data-dir={self.user_data_dir}")
            self._info(f"Profile cô lập: {self.user_data_dir}")
        self._proc = subprocess.Popen(cmd, cwd=str(self.exe_path.parent))
        target = wait_for_page_target(
            port=self.debug_port,
            title_contains=self.window_title,
            timeout=self.startup_timeout,
        )
        self._info(f"Renderer sẵn sàng: {target.title}")
        client = CdpClient(ws_url=target.ws_url).connect()
        self._wait_api_ready(client)
        self.client = client
        return client

    def connect_existing(self) -> CdpClient:
        """Attach to an already-debuggable instance without relaunching."""
        target = wait_for_page_target(
            port=self.debug_port, title_contains=self.window_title, timeout=self.startup_timeout
        )
        client = CdpClient(ws_url=target.ws_url).connect()
        self._wait_api_ready(client)
        self.client = client
        return client

    def _wait_api_ready(self, client: CdpClient, timeout: float = 30.0) -> None:
        """Wait until window.api is exposed (renderer finished bootstrapping)."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if client.api_method_count() > 0:
                    return
            except CdpError:
                pass
            time.sleep(0.5)
        raise CdpError("window.api không sẵn sàng (renderer chưa bootstrap)")

    # --------------------------------------------------------- window mgmt
    def bring_to_front(self) -> bool:
        """Restore + foreground the app window (best-effort, by title)."""
        hwnd = self._find_window()
        if not hwnd:
            return False
        SW_RESTORE = 9
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return True

    def _find_window(self) -> int:
        result = {"hwnd": 0}
        target = self.window_title.lower()

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def enum_proc(hwnd, _lparam):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if target in buf.value.lower() and user32.IsWindowVisible(hwnd):
                    result["hwnd"] = hwnd
                    return False
            return True

        user32.EnumWindows(enum_proc, 0)
        return result["hwnd"]

    # ------------------------------------------------------------- teardown
    def close(self, terminate_app: bool = True) -> None:
        if self.client:
            self.client.close()
            self.client = None
        if terminate_app and self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=10)
            except Exception:
                try:
                    subprocess.run(["taskkill", "/PID", str(self._proc.pid), "/F", "/T"],
                                   capture_output=True, text=True)
                except Exception:
                    pass
            self._proc = None

    def __enter__(self) -> "AppController":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
