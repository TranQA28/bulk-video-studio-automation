# CHANGELOG

Tất cả thay đổi đáng kể của hệ thống automation được ghi tại đây.
Tuân theo Semantic Versioning (MAJOR.MINOR.PATCH).

## [v0.7.0] — 2026-06-20

Giao diện chuyên nghiệp (đen + xanh dương) + Nguồn dữ liệu ngoài (tải video).

### Giao diện
- Thiết kế lại toàn bộ: theme **đen**, nút **xanh dương**, layout 2 cột chuyên nghiệp
  (card, tab, thanh tiến trình phát sáng, bảng kết quả sticky-header, glow xanh).
- `index.html` + `style.css` + `app.js` viết lại; `server/app.py` mount UI ở `/`
  (index/style/app cùng cấp → chạy cả local lẫn GitHub Pages).

### File mới — Nguồn dữ liệu / Downloader
- `automation/downloader/engine.py` — `download_videos()` bằng **yt-dlp**
  (YouTube/TikTok/Facebook/Instagram/link .mp4…), trỏ FFmpeg bundled để ghép luồng.
- `automation/downloader/sources.py` — `parse_url_list()` (tách link từ text),
  `sheet_to_urls()` (đọc Google Sheet công khai qua CSV export, lấy mọi ô link).
- `server/app.py` — `DownloadController` + endpoints `/api/sources/preview`,
  `/api/download/start|stop|status`. Tải về thẳng thư mục **Input** rồi sẵn sàng render.

### Khu "Nguồn dữ liệu" trên giao diện
- Tab **Danh sách link** (dán URL) hoặc **Google Sheet** → Xem trước → Tải về Input.
- Tải xong tự quét lại Input để render.

### Kiểm thử đã chạy
- UI phục vụ ở `/`, `/style.css`, `/app.js` — **PASS**.
- `/api/sources/preview` tách link — **PASS**.
- **Tải video thật** (`/api/download/start` link mp4 mẫu) → file về Input, done 1/1 — **PASS**.

### Phụ thuộc
- Thêm `yt-dlp` (đã cài). requirements.txt cập nhật.

---

## [v0.6.0] — 2026-06-19

GitHub Pages-ready: host giao diện online (điều khiển agent cục bộ).

### File mới
- `docs/` — bản giao diện cho GitHub Pages (index.html/style.css/app.js + `.nojekyll`).
- `config.example.json` — mẫu config (config.json thật bị .gitignore vì chứa path riêng máy).
- `.gitignore` — loại build/dist/logs/backups/profile/Input/output/config cá nhân.

### File sửa
- `server/app.py` — thêm **CORSMiddleware** (`*`) để trang github.io gọi được agent local.
- `server/static/app.js` + `index.html` + `style.css` — **API_BASE cấu hình được**:
  ô "Agent URL" + đèn báo kết nối + banner hướng dẫn khi chưa kết nối. Bản phục vụ cục bộ
  vẫn dùng same-origin; bản trên Pages trỏ tới `http://127.0.0.1:8787` (đổi được).

### Mô hình
- Pages = chỉ giao diện (tĩnh). Render vẫn ở agent cục bộ (`.exe`/`web.py`). Cùng máy →
  kết nối thẳng 127.0.0.1; máy khác → cần tunnel.

### Kiểm thử đã chạy
- Server + **CORS header** (`Access-Control-Allow-Origin: *`) với Origin github.io — **PASS**.
- `docs/` tạo từ static, server vẫn phục vụ UI — **PASS**.

### Git
- Khởi tạo repo tại `C:\BulkAuto`, commit đầu. Push do người dùng thực hiện (tài khoản riêng).

---

## [v0.5.0] — 2026-06-19

Giao diện Web + phần mềm Desktop (.exe) — cùng 1 codebase, tái sử dụng toàn bộ `automation/`.

### Kiến trúc
- Render chạy **cục bộ** (app + FFmpeg ở máy này) ⇒ "web" = web-server chạy localhost,
  mở trong trình duyệt; "desktop" = đóng gói cùng server vào 1 .exe có cửa sổ riêng.

### File mới
- `automation/server/app.py` — FastAPI: `RunController` (chạy orchestrator nền, bắt log
  + parse tiến trình, Stop) + REST: `/api/config` (get/save), `/api/scan`, `/api/run`,
  `/api/stop`, `/api/status`, `/api/health`, `/` (UI).
- `automation/server/static/` — `index.html` + `style.css` + `app.js` (dashboard:
  form cấu hình, quét Input, nút Render/Dừng, thanh tiến trình, log trực tiếp, bảng kết quả).
- `web.py` — chạy web mode (mở trình duyệt tại http://127.0.0.1:8787).
- `desktop.py` — chạy desktop mode (cửa sổ pywebview bao quanh web app).
- `build_exe.py` — đóng gói PyInstaller → `dist\BulkAutoStudio.exe` (1 file).

### File sửa
- `affiliate_reels.py` — thêm `request_stop()` + kiểm tra cờ dừng trong vòng lặp run_all.
- `requirements.txt` — thêm fastapi, uvicorn, pywebview, pyinstaller.

### Kiểm thử đã chạy
- Endpoints: health/config(get+save roundtrip)/scan/status/index/static — **PASS**.
- **Render full qua web** (`POST /api/run` test_mode): preparing→running→**done 1/1**,
  trả kết quả có cấu trúc (output/style/speed/whisper) — **PASS**.
- pywebview window smoke (mở+đóng) trên WebView2 — **PASS**.

---

## [v0.4.0] — 2026-06-19

Tinh chỉnh randomizer: speed "tùy theo video" + tôn trọng phụ đề sẵn có.

### File mới
- `automation/randomizer/speed_policy.py` — `SpeedPolicy`:
  - `decide(video)` tự phát hiện video **đã tua sẵn** → áp dụng dải **0.95–1.00**
    (chỉnh chậm lại); video thường → **1.00–1.50**.
  - Chế độ: `auto` (marker → heuristic), `marker` (token tên file `tua/fast/x2…` hoặc
    folder `_fast`), `heuristic` (đếm tốc độ cắt cảnh bằng FFmpeg trên N giây đầu), `off`.
  - `has_existing_subtitles(video)` (ffprobe) — phát hiện video đã có luồng phụ đề.

### File sửa
- `affiliate_reels.py` — mỗi video: `SpeedPolicy.decide()` → truyền `source_is_fast`
  vào randomizer; log khi phát hiện đã tua / đã có sub.
- `config.py` + `config.json` — `speed_mode`, `fast_markers`, `scene_threshold`,
  `fast_cuts_per_sec`, `speed_sample_seconds`.

### Theo yêu cầu của bạn
- **Speed tùy video**: video đã tua → chỉnh chậm về bình thường; còn lại tua nhẹ→vừa.
- **Phụ đề**: app **vốn đã** tự bỏ qua phụ đề khi video có sub sẵn (không chồng chữ —
  autoPipeline xác nhận). Orchestrator phát hiện & ghi log rõ; KHÔNG đè lên sub cũ.
- Subtitle: giữ cả 5 preset · Smart Beat: giữ ~75% (theo lựa chọn của bạn).

### Kiểm thử đã chạy
- Unit: marker (word-boundary, folder), heuristic trên clip thật, phát hiện sub — **PASS**.
- **Live render 2 video**: `test_clip_01.mp4` (thường) → speed **1.46**;
  `test_clip_02_tua.mp4` (marker) → *"đã tua → chỉnh chậm"* speed **0.95**. **2/2 PASS.**

---

## [v0.3.0] — 2026-06-19

Wire logo / intro / outro / nhạc vào randomizer (mỗi video đa dạng hơn).

### File mới
- `automation/randomizer/assets.py` — `AssetPicker`: quét folder logo (ảnh) /
  intro / outro (video), chọn ngẫu nhiên mỗi video theo xác suất (hoặc bỏ qua),
  anti-repeat. Folder rỗng = no-op an toàn.

### File sửa
- `randomizer.py` — `Randomizer` nhận `assets` + `music_mode`; bơm
  `logoPath/introPath/outroPath` per-video; toggle `autoSelectMusic` theo mode;
  asset đưa vào signature (anti-repeat).
- `affiliate_reels.py` — `_setup_music()` chọn nguồn nhạc (folder/library/off) và set
  `musicFolder` 1 lần; gắn `AssetPicker`; log nhạc/asset vào INFO + CSV.
- `config.py` + `config.json` — thêm `logo_folder/intro_folder/outro_folder` + xác suất
  `logo_prob/intro_prob/outro_prob`.

### Cơ chế (đã xác minh từ source app)
- `reelsPreset.ts buildReelsResolved` dùng `s.logoPath` (watermark), `s.introPath`,
  `s.outroPath` ⇒ set qua `autoSaveSettings` là áp dụng.
- Nhạc chế độ folder: `autoSelectMusic=false` + `musicFolder` ⇒ pipeline `pickTrack`
  mỗi video (không cần import thư viện).

### Kiểm thử đã chạy
- Unit: AssetPicker scan/pick/skip/anti-repeat; Randomizer bơm asset + toggle music — **PASS**.
- **Live render với assets**: tạo logo/intro/outro/nhạc mẫu (ffmpeg) → render →
  output **21.47s** (= 17.4s nội dung + 2s intro + 2s outro), 1080×1920, có audio aac.
  ⇒ intro/outro/nhạc **thực sự được nhúng**. **1/1 thành công.**

---

## [v0.2.1] — 2026-06-19

Live render PROVEN end-to-end (1 video → file thật trong 'Video Da Sua').

### Sửa lỗi (phát hiện khi chạy thật)
- **`autoCreateJobs` cần ProductInfo đủ field**: copy generator của app gọi `.trim()`
  trên mọi field → truyền `{}` gây `Cannot read properties of undefined`. Thêm
  `empty_product()` (9 field rỗng) và merge vào product.
- **Monitoring chuyển sang API** (`autoJobs`/`autoState`/`musicDashboard`) thay vì đọc
  SQLite: mở DB với `immutable=1` trên DB đang ghi (WAL) thấy snapshot rỗng
  (`no such table`). Hỏi qua IPC luôn chính xác, tránh lock/WAL.
- **Logger UTF-8**: `sys.stdout.reconfigure(utf-8, replace)` — console cp1252 crash
  với tiếng Việt/emoji.
- **AppController**: thêm `user_data_dir` (chạy profile cô lập an toàn) + `close()` nay
  terminate process app đã mở; orchestrator tự lấy `dbPath` qua `getPaths()`.

### Kết quả chạy thật (profile cô lập, port 9233)
- test_clip_01.mp4 → `Video Da Sua\2026-06-19\test_clip_01__reels.mp4` (2.86MB) +
  thumbnail. ffprobe: **1080×1920 h264 15.8s**. status=completed. randomize:
  style=professional speed=1.25 preset=luxury. **1/1 thành công.**

### Lưu ý môi trường
- App của user đang chạy **elevated** (do installer) → context thường **không kill được**
  ("Access denied"). Để chạy trên **profile thật**, cần đóng app đang chạy trước, hoặc
  chạy automation với quyền Administrator. Bản test dùng profile cô lập nên không bị ảnh hưởng.

---

## [v0.2.0] — 2026-06-19

Giai đoạn 5: Workflow orchestrator + Randomizer per-video.

### File mới
- `automation/randomizer/randomizer.py` — `Randomizer.next_profile()` sinh partial
  settings ngẫu nhiên mỗi video; giá trị giới hạn theo type thật của app; anti-repeat
  (không lặp signature liên tiếp); luật speed 1.00–1.50 (thường) / 0.95–1.00 (đã tua);
  Auto Color luôn bật.
- `automation/workflow/affiliate_reels.py` — `AffiliateReelsOrchestrator`:
  `prepare()` (launch + wire FFmpeg qua `saveSettings` + set output 'Video Da Sua' +
  check whisper), `scan()` (`autoScan`), `run_all()` (concurrency=1, mỗi video:
  randomize → `autoSaveSettings` → `autoCreateJobs` → `autoStart` → chờ render qua
  giám sát app.db read-only → ghi CSV), retry lỗi 1 lần.

### File sửa
- `automation/config/config.py` + `config.json` — thêm `ffmpeg_path`, `ffprobe_path`
  (trỏ ffmpeg bundled trong gói), `job_timeout`.
- `run.py` — thêm lệnh `run` (full workflow) và `randdemo`.
- `tests/test_smoke.py` — thêm test randomizer (valid values, anti-repeat, speed rule).

### Kiểm thử đã chạy
- Unit: import toàn bộ (run + workflow + randomizer), randomizer valid+anti-repeat (50 mẫu),
  speed rule fast-source (20 mẫu), orchestrator construct — **PASS**.
- `python run.py randdemo` in 3 profile khác biệt — **PASS**.
- Chưa chạy live render (cần video trong Input + whisper env; sẽ đóng/mở lại app).

### Quan trọng / giới hạn
- Auto pipeline **luôn burn phụ đề khi whisper bật** (`whisperOk && !video có sub sẵn`);
  KHÔNG có cờ tắt phụ đề per-video ⇒ style "Không phụ đề" (#4) không khả dụng qua settings.
- Look phụ đề do `subtitlePreset` quyết định (clean/minimal/modern/luxury/review).

### Rollback
- Vẫn hoàn toàn rollback được (xóa `C:\BulkAuto`). Chưa sửa file nào của app.

---

## [v0.1.0] — 2026-06-19

Giai đoạn 1–4: phân tích, kiến trúc, thiết kế module, tạo project + lõi chạy thật.

### Phân tích (chỉ đọc, không sửa app)
- Xác định Bulk Video Studio là **Electron app** (Electron 31.7.7 / Chromium 126),
  dữ liệu trong **SQLite** `%APPDATA%\bulk-video-studio\data\app.db` (better-sqlite3, WAL).
- Trích & đọc source trong `app.asar` (phân tích kiến trúc — không phá vỡ bảo vệ):
  renderer expose **145 IPC method** `window.api.*`; bảng `auto_affiliate_settings`
  ánh xạ 1:1 với toàn bộ Advanced Settings.
- **Kiểm chứng CDP**: kết nối remote-debugging, gọi `window.api.autoGetSettings()`
  thành công ⇒ chiến lược điều khiển qua API được chứng minh khả thi.

### File mới
- `automation/core/cdp_client.py` — CDP client websocket thuần stdlib
  (hàm: `CdpClient.connect/evaluate/call_api/api_method_count`, `list_targets`,
  `wait_for_page_target`).
- `automation/core/app_controller.py` — vòng đời app (`launch`, `kill_existing`,
  `connect_existing`, `bring_to_front` qua user32/ctypes).
- `automation/core/db_reader.py` — giám sát SQLite read-only + `backup()` app.db.
- `automation/config/config.py` — `Config` (load/save JSON, `ensure_dirs`).
- `automation/logger/logger.py` — `get_logger` + `RunLogger` (CSV audit per video).
- `run.py` — CLI: `smoke`, `status`, `backup`.
- `tests/test_smoke.py` — unit (config, ws-parse, masking) + integration opt-in.
- `config.json`, `requirements.txt`, `README.md`.

### Kiểm thử đã chạy
- Unit (stdlib): imports, parse ws-url, config roundtrip, DbReader đọc app.db thật — **PASS**.
- Integration (class production `CdpClient` vs instance cô lập port 9224):
  tìm target, 145 method, `autoGetSettings`/`checkFfmpeg`/`getPaths` — **PASS**.
- Không đụng instance app của người dùng (PID 6148) và không ghi app.db thật.

### Rollback
- Toàn bộ nằm trong `C:\BulkAuto` (project mới, độc lập). Xóa thư mục = rollback hoàn toàn.
- Chưa sửa bất kỳ file nào của Bulk Video Studio.

### Hạn chế / việc tiếp theo
- FFmpeg/ffprobe chưa cấu hình trong app (cần cho render thật).
- Module workflow (import→settings→randomize→render→monitor), randomizer,
  downloader: các giai đoạn kế tiếp.
