# Bulk Video Studio — Automation System

Hệ thống tự động hóa cho **Bulk Video Studio** (Electron desktop app).

## Kiến trúc (đã kiểm chứng thực tế)

Bulk Video Studio là một **Electron app** (Chromium 126 / Electron 31.7.7) với
kho dữ liệu **SQLite** (`%APPDATA%\bulk-video-studio\data\app.db`, better-sqlite3 WAL).
Renderer expose **145 IPC method** qua `window.api.*` (contextBridge).

Vì vậy chiến lược automation **không dùng pixel/OCR** mà điều khiển app qua
**chính API của nó** — đây là LEVEL 1/2 (control thật, độc lập DPI/độ phân giải)
ánh xạ cho Electron:

| Lớp | Cách làm | Trạng thái |
|-----|----------|-----------|
| **LEVEL 1/2** | CDP → `window.api.*` (IPC bridge thật) | ✅ Đã chứng minh chạy |
| Giám sát | Đọc `app.db` read-only (immutable) | ✅ |
| LEVEL 3 | OCR / template matching | Dự phòng (chưa cần) |
| LEVEL 4 | Mouse theo tọa độ động | Dự phòng cuối |

### Module
```
automation/
  core/        cdp_client, app_controller, db_reader   (lõi — đã xong)
  config/      config loader + config.json
  logger/      logging + CSV audit per video
  workflow/    affiliate_reels orchestrator            (giai đoạn sau)
  randomizer/  per-video random profile                (giai đoạn sau)
  downloader/  web/sheet downloader                    (chờ cấp quyền)
  ...
```

## 3 cách dùng

### 1) Phần mềm Desktop (1 file .exe — khuyến nghị cho nhân viên)
```
dist\BulkAutoStudio.exe   ← double-click là chạy, KHÔNG cần cài Python
```
Mở ra cửa sổ riêng với dashboard đầy đủ. Build lại: `python build_exe.py`.

### 2) Web (mở trong trình duyệt)
```bash
pip install -r requirements.txt
python web.py             # tự mở http://127.0.0.1:8787
```

### 3) Dòng lệnh (CLI)
```bash
python run.py run         # render hàng loạt từ Input
python run.py status | backup | randdemo
```

> Cả 3 đều dùng chung lõi `automation/` và **render cục bộ** qua Bulk Video Studio + FFmpeg.

## Nguồn dữ liệu — tải video từ bên ngoài
Trên giao diện, khu **🔗 Nguồn dữ liệu**:
- **Danh sách link**: dán URL (YouTube / TikTok / Facebook / Instagram / link `.mp4`…),
  mỗi dòng một link → **Tải về Input** (engine: yt-dlp + FFmpeg).
- **Google Sheet**: dán link Sheet công khai → agent đọc các ô chứa link → tải hàng loạt.
- Tải xong tự quét lại Input, sẵn sàng bấm **Render**.

> Nguồn cần đăng nhập (tài khoản riêng, web nội bộ) sẽ thêm connector khi bạn cấp quyền.

## Đưa giao diện lên GitHub Pages (online)

> **Quan trọng:** GitHub Pages chỉ host **giao diện** (file tĩnh). Việc render vẫn chạy
> trên **agent cục bộ** = `BulkAutoStudio.exe` hoặc `python web.py` trên máy có Bulk Video
> Studio. Trang online chỉ là "điều khiển từ xa".

**Cách hoạt động:** thư mục `docs/` chứa giao diện; bật GitHub Pages trỏ vào `/docs`.
Mở trang `https://<user>.github.io/<repo>/`, nhập địa chỉ agent (mặc định
`http://127.0.0.1:8787`) ở góc trên, bấm **Kết nối**.
- **Cùng máy** (mở trang trên chính máy chạy agent): kết nối thẳng `127.0.0.1` — chạy ngay.
- **Máy/điện thoại khác**: agent chỉ lắng nghe `127.0.0.1`, cần mở tunnel
  (vd `cloudflared tunnel --url http://127.0.0.1:8787`) rồi dán URL tunnel vào ô agent.

**Đẩy lên GitHub:**
```bash
cd C:\BulkAuto
git remote add origin https://github.com/<user>/<repo>.git
git push -u origin main
# Rồi: Settings → Pages → Source: Deploy from a branch → main → /docs → Save
```

## Yêu cầu
- **Python 3.11+** (khuyến nghị 3.12+). Lõi automation **chỉ dùng stdlib** —
  smoke test chạy không cần cài gì.
- Bulk Video Studio đã cài (đường dẫn exe trong `config.json`).
- Để **render thật**: cần FFmpeg + ffprobe và môi trường Python/faster-whisper
  của app (hiện `checkFfmpeg` báo chưa cấu hình — xem mục Hạn chế).

## Sử dụng
```bash
python run.py status            # đọc app.db: số video, hàng đợi, job gần đây (read-only)
python run.py backup            # backup app.db trước khi thay đổi
python run.py randdemo          # in 3 profile random (không cần app)
python run.py smoke             # ⚠ đóng & mở lại app, kết nối CDP, đọc settings
python run.py run --input DIR   # ⚠ FULL: scan -> random mỗi video -> render -> 'Video Da Sua'
```
> Lệnh có ⚠ sẽ **đóng instance app đang chạy** rồi mở lại với cờ
> `--remote-debugging-port`. Chạy khi bạn sẵn sàng để app khởi động lại.

### Logo / Intro / Outro / Nhạc (randomize mỗi video)
Khai báo các folder trong `config.json` (để trống = bỏ qua):
```json
"logo_folder":  "C:\\...\\logos",     "logo_prob":  0.7,
"intro_folder": "C:\\...\\intros",    "intro_prob": 0.4,
"outro_folder": "C:\\...\\outros",    "outro_prob": 0.4,
"music_folder": "C:\\...\\music"
```
- Logo: ảnh (.png/.jpg/.webp) — chèn watermark. Intro/Outro: video (.mp4/.mov…).
- Nhạc: có `music_folder` ⇒ chế độ folder (pipeline tự chọn bài mỗi video); nếu trống mà
  Music Library có bài ⇒ dùng thư viện; cả hai trống ⇒ tắt nhạc.
- Mỗi video chọn ngẫu nhiên (theo xác suất) + chống lặp asset liên tiếp.

### Tốc độ theo từng video (đã tua → chỉnh chậm)
`config.json` → `speed_mode`:
- `auto` (mặc định): ưu tiên **marker** tên file (`tua`, `fast`, `x2`… hoặc folder `_fast`)
  → coi là đã tua → dải **0.95–1.00**; nếu không có marker thì dùng **heuristic** (đếm
  tốc độ cắt cảnh bằng FFmpeg). Video thường → **1.00–1.50**.
- `marker` / `heuristic` / `off`. Marker là cách chắc chắn 100%.
- Video đã có **luồng phụ đề sẵn** → app tự bỏ qua phụ đề (không chồng/đè lên sub cũ).

### Chạy thử render thật
1. Cài xong gói (`BAM_1_LAN_CAI_DAT_CHO_NHAN_VIEN.bat`) để có Python + faster-whisper.
2. Bỏ vài file video vào `C:\BulkAuto\Input`.
3. `python run.py run` → xem tiến trình + file CSV trong `logs/`, kết quả trong `Video Da Sua`.

## Test
```bash
set RUN_APP_TESTS=1   # bật test tích hợp (mở app thật); bỏ qua nếu chỉ chạy unit
python -m pytest tests/
```

## Hạn chế đã biết
- **FFmpeg/ffprobe chưa cấu hình** trong app → render sẽ lỗi cho tới khi set
  `ffmpegPath`/`ffprobePath` (qua Settings hoặc `saveSettings`).
- **Randomizer per-video**: queue đọc settings global tại lúc job chạy, nên mỗi
  video một cấu hình ⇒ phải chạy concurrency=1 và bơm settings trước từng video
  (sẽ làm ở module workflow/randomizer).
- **Downloader**: chờ bạn cấp quyền truy cập web/sheet/nguồn video.

## An toàn dữ liệu
- KHÔNG ghi trực tiếp `app.db`; chỉ đọc read-only để giám sát.
- Mọi thay đổi đi qua `window.api.*` (chính app ghi DB của nó).
- `run.py backup` sao lưu bộ ba `app.db (+ -wal/-shm)` trước khi chạy.
