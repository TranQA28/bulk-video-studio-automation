"""
Nguồn dữ liệu (data sources) — biến link/sheet/folder thành danh sách URL video.

- parse_url_list: tách danh sách URL từ text (mỗi dòng / phẩy / khoảng trắng).
- sheet_to_urls: đọc Google Sheet (public) qua bản xuất CSV, lấy mọi ô là http(s).

Không cần credential cho Sheet công khai (chia sẻ "ai có link đều xem"). Nguồn cần
đăng nhập sẽ thêm connector riêng khi bạn cấp quyền.
"""
from __future__ import annotations

import csv
import io
import re
import urllib.request

_URL_RE = re.compile(r"https?://[^\s,\"'<>]+", re.IGNORECASE)


def parse_url_list(text: str) -> list[str]:
    if not text:
        return []
    urls = _URL_RE.findall(text)
    # de-dup, keep order
    seen: set[str] = set()
    out: list[str] = []
    for u in urls:
        u = u.rstrip(").,;")
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def _sheet_csv_url(sheet_url: str) -> str | None:
    """Chuyển URL Google Sheet thành URL xuất CSV."""
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", sheet_url)
    if not m:
        return None
    sid = m.group(1)
    gid_m = re.search(r"[#&?]gid=(\d+)", sheet_url)
    gid = gid_m.group(1) if gid_m else "0"
    return f"https://docs.google.com/spreadsheets/d/{sid}/export?format=csv&gid={gid}"


def sheet_to_urls(sheet_url: str, timeout: float = 20.0) -> list[str]:
    """Đọc Google Sheet công khai → trả về mọi URL http(s) trong các ô."""
    csv_url = _sheet_csv_url(sheet_url)
    if not csv_url:
        # maybe the user pasted a direct CSV link already
        csv_url = sheet_url
    req = urllib.request.Request(csv_url, headers={"User-Agent": "Mozilla/5.0 BulkAuto"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", "ignore")
    urls: list[str] = []
    seen: set[str] = set()
    for row in csv.reader(io.StringIO(raw)):
        for cell in row:
            for u in _URL_RE.findall(cell):
                u = u.rstrip(").,;")
                if u not in seen:
                    seen.add(u)
                    urls.append(u)
    return urls
