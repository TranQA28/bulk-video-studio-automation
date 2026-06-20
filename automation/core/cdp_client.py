"""
Chrome DevTools Protocol (CDP) client — stdlib only, no third-party deps.

This is the LEVEL 1/2 automation surface for the Electron app: instead of
clicking pixels, we connect to the renderer over CDP and call the app's own
`window.api.*` IPC bridge directly. Proven to expose 145 methods.

Compatible with Python 3.11+ (recommended 3.12+).
"""
from __future__ import annotations

import base64
import json
import os
import socket
import struct
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Any


class CdpError(RuntimeError):
    """Raised when a CDP call fails or the JS expression throws."""


@dataclass
class CdpTarget:
    id: str
    title: str
    url: str
    ws_url: str
    type: str


def _http_get_json(url: str, timeout: float = 5.0) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore"))


def list_targets(host: str = "127.0.0.1", port: int = 9222, timeout: float = 5.0) -> list[CdpTarget]:
    """List debuggable targets via the DevTools HTTP endpoint."""
    raw = _http_get_json(f"http://{host}:{port}/json", timeout=timeout)
    out: list[CdpTarget] = []
    for t in raw:
        out.append(
            CdpTarget(
                id=t.get("id", ""),
                title=t.get("title", ""),
                url=t.get("url", ""),
                ws_url=t.get("webSocketDebuggerUrl", ""),
                type=t.get("type", ""),
            )
        )
    return out


def wait_for_page_target(
    host: str = "127.0.0.1",
    port: int = 9222,
    title_contains: str = "Bulk Video Studio",
    timeout: float = 30.0,
    poll: float = 0.5,
) -> CdpTarget:
    """Poll the DevTools endpoint until a matching page target is ready."""
    deadline = time.time() + timeout
    last_err: Exception | None = None
    while time.time() < deadline:
        try:
            for t in list_targets(host, port):
                if t.type == "page" and t.ws_url and (title_contains in t.title or title_contains in t.url):
                    return t
            # fall back: any page target
            for t in list_targets(host, port):
                if t.type == "page" and t.ws_url:
                    return t
        except Exception as e:  # endpoint not up yet
            last_err = e
        time.sleep(poll)
    raise CdpError(f"No page target on {host}:{port} within {timeout}s (last error: {last_err})")


@dataclass
class CdpClient:
    """Minimal CDP websocket client. Synchronous request/response by message id."""

    ws_url: str
    timeout: float = 60.0
    _sock: socket.socket | None = field(default=None, repr=False)
    _msg_id: int = 0
    _recv_buf: bytes = field(default=b"", repr=False)

    # ----------------------------------------------------------------- connect
    def connect(self) -> "CdpClient":
        host, port, path = self._parse_ws_url(self.ws_url)
        sock = socket.create_connection((host, port), timeout=self.timeout)
        sock.settimeout(self.timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        sock.sendall(req.encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = sock.recv(1)
            if not chunk:
                raise CdpError("WebSocket handshake closed early")
            resp += chunk
        if b" 101 " not in resp.split(b"\r\n", 1)[0]:
            raise CdpError(f"WebSocket handshake failed: {resp[:120]!r}")
        self._sock = sock
        return self

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            finally:
                self._sock = None

    def __enter__(self) -> "CdpClient":
        return self.connect()

    def __exit__(self, *exc: object) -> None:
        self.close()

    @staticmethod
    def _parse_ws_url(ws_url: str) -> tuple[str, int, str]:
        # ws://127.0.0.1:9222/devtools/page/XXXX
        rest = ws_url.split("://", 1)[1]
        netloc, _, path = rest.partition("/")
        host, _, port = netloc.partition(":")
        return host, int(port or "80"), "/" + path

    # ----------------------------------------------------------- frame io
    def _send_frame(self, payload: bytes) -> None:
        assert self._sock is not None, "not connected"
        header = bytearray([0x81])  # FIN + text frame
        n = len(payload)
        mask = os.urandom(4)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def _recv_exact(self, n: int) -> bytes:
        assert self._sock is not None
        while len(self._recv_buf) < n:
            chunk = self._sock.recv(65536)
            if not chunk:
                raise CdpError("WebSocket closed during recv")
            self._recv_buf += chunk
        out, self._recv_buf = self._recv_buf[:n], self._recv_buf[n:]
        return out

    def _recv_frame(self) -> tuple[int, bytes]:
        b0 = self._recv_exact(1)[0]
        opcode = b0 & 0x0F
        b1 = self._recv_exact(1)[0]
        ln = b1 & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", self._recv_exact(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", self._recv_exact(8))[0]
        data = self._recv_exact(ln) if ln else b""
        return opcode, data

    def _recv_message(self) -> dict[str, Any]:
        """Reassemble a (possibly fragmented) text message, handle ping/close."""
        buf = b""
        while True:
            opcode, data = self._recv_frame()
            if opcode == 0x9:  # ping -> pong
                self._send_pong(data)
                continue
            if opcode == 0x8:  # close
                raise CdpError("WebSocket closed by peer")
            if opcode == 0xA:  # pong
                continue
            buf += data
            # opcode 0x1 text / 0x0 continuation; assume FIN handled by length
            try:
                return json.loads(buf.decode("utf-8", "ignore"))
            except json.JSONDecodeError:
                continue  # need more fragments

    def _send_pong(self, payload: bytes) -> None:
        assert self._sock is not None
        header = bytearray([0x8A])
        n = len(payload)
        mask = os.urandom(4)
        header.append(0x80 | n)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    # ------------------------------------------------------------- commands
    def _next_id(self) -> int:
        self._msg_id += 1
        return self._msg_id

    def send_command(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        mid = self._next_id()
        self._send_frame(json.dumps({"id": mid, "method": method, "params": params or {}}).encode())
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            msg = self._recv_message()
            if msg.get("id") == mid:
                if "error" in msg:
                    raise CdpError(f"{method} -> {msg['error']}")
                return msg.get("result", {})
            # else: an event for another id; ignore (we don't buffer events here)
        raise CdpError(f"Timeout waiting for response to {method}")

    def evaluate(self, expression: str, await_promise: bool = True) -> Any:
        """Run JS in the renderer main world; return the value (by value)."""
        res = self.send_command(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": await_promise,
                "userGesture": True,
            },
        )
        if res.get("exceptionDetails"):
            ex = res["exceptionDetails"]
            desc = ex.get("exception", {}).get("description") or ex.get("text") or str(ex)
            raise CdpError(f"JS exception: {desc}")
        return res.get("result", {}).get("value")

    def call_api(self, method: str, *args: Any) -> Any:
        """
        Invoke `window.api[method](...args)` with JSON-serialised arguments and
        return the resolved value. This is the primary automation entry point.
        """
        args_json = json.dumps(list(args))
        expr = (
            "(async () => {"
            f"  const a = {args_json};"
            f"  if (!window.api || typeof window.api[{json.dumps(method)}] !== 'function')"
            f"    throw new Error('window.api.{method} is not a function');"
            f"  return await window.api[{json.dumps(method)}](...a);"
            "})()"
        )
        return self.evaluate(expr, await_promise=True)

    def api_method_count(self) -> int:
        return int(self.evaluate("window.api ? Object.keys(window.api).length : 0", await_promise=False) or 0)
