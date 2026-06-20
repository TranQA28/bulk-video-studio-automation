"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);

// API base: empty = same-origin (local agent). On GitHub Pages / file://, default to
// the local agent and let the user override (saved in localStorage).
const servedRemotely = location.protocol === "file:" || /github\.io$/.test(location.hostname);
let API_BASE = localStorage.getItem("agentUrl") || (servedRemotely ? "http://127.0.0.1:8787" : "");

const api = async (url, opts) => (await fetch(API_BASE + url, opts)).json();
const post = (url, body) =>
  api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

let runTimer = null, dlTimer = null, srcType = "urls";

// ---------------- connection ----------------
async function checkConnection() {
  try {
    const r = await fetch(API_BASE + "/api/health", { cache: "no-store" });
    $("#connDot").className = "dot " + (r.ok ? "on" : "off");
    $("#agentBanner").classList.toggle("hidden", r.ok);
    return r.ok;
  } catch {
    $("#connDot").className = "dot off";
    $("#agentBanner").classList.remove("hidden");
    return false;
  }
}
async function connectAgent() {
  API_BASE = $("#agentUrl").value.trim().replace(/\/+$/, "");
  localStorage.setItem("agentUrl", API_BASE);
  if (await checkConnection()) { await loadConfig(); pollRun(); }
}

// ---------------- config ----------------
async function loadConfig() {
  const cfg = await api("/api/config");
  $$("[data-key]").forEach((el) => {
    const k = el.dataset.key;
    if (!(k in cfg)) return;
    let v = cfg[k];
    if (Array.isArray(v)) v = v.join(", ");
    el.type === "checkbox" ? (el.checked = !!v) : (el.value = v);
  });
}
async function saveConfig() {
  const patch = {};
  $$("[data-key]").forEach((el) => { patch[el.dataset.key] = el.type === "checkbox" ? el.checked : el.value; });
  const r = await post("/api/config", patch);
  const m = $("#configMsg");
  m.textContent = r.ok ? "✓ Đã lưu" : "✗ Lỗi"; m.style.color = r.ok ? "var(--green)" : "var(--red)";
  setTimeout(() => (m.textContent = ""), 2500);
}

// ---------------- sources / download ----------------
function srcValue() { return srcType === "sheet" ? $("#sheetInput").value.trim() : $("#urlInput").value.trim(); }
async function previewSource() {
  const r = await post("/api/sources/preview", { source_type: srcType, value: srcValue() });
  $("#previewMsg").textContent = r.ok ? `Tìm thấy ${r.count} link` + (r.count ? ": " + r.urls.slice(0, 3).join("  ") + (r.count > 3 ? " …" : "") : "") : "⚠ " + (r.error || "lỗi");
}
async function startDownload() {
  const r = await post("/api/download/start", { source_type: srcType, value: srcValue() });
  if (!r.ok) { alert(r.error || "Không tải được"); return; }
  startDlPolling();
}
async function stopDownload() { await post("/api/download/stop", {}); }
function startDlPolling() { if (dlTimer) clearInterval(dlTimer); pollDl(); dlTimer = setInterval(pollDl, 1500); }
async function pollDl() {
  let s; try { s = await api("/api/download/status"); } catch { return; }
  $("#downloadBtn").disabled = s.running; $("#dlStopBtn").disabled = !s.running;
  $("#dlFill").style.width = (s.pct || 0) + "%";
  const log = $("#dlLog"); const bottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  log.textContent = (s.log || []).join("\n"); if (bottom) log.scrollTop = log.scrollHeight;
  if (!s.running && (s.status === "done" || s.status === "error" || s.status === "stopped")) {
    $("#previewMsg").textContent = s.message || "";
    if (dlTimer) { clearInterval(dlTimer); dlTimer = null; }
    scan();
  }
}

// ---------------- scan + run ----------------
async function scan() {
  const r = await api("/api/scan?input=" + encodeURIComponent($('[data-key="input_folder"]').value));
  $("#scanResult").textContent = r.error ? "⚠ " + r.error
    : `Tìm thấy ${r.count} video` + (r.count ? ": " + r.videos.slice(0, 4).join(", ") + (r.count > 4 ? "…" : "") : "");
}
async function startRun() {
  await saveConfig();
  const r = await post("/api/run", { test_mode: $("#testMode").checked });
  if (!r.ok) { alert(r.error || "Không khởi động được"); return; }
  startRunPolling();
}
async function stopRun() { await post("/api/stop", {}); }
function startRunPolling() { if (runTimer) clearInterval(runTimer); pollRun(); runTimer = setInterval(pollRun, 1500); }
const LABEL = { idle: "Sẵn sàng", preparing: "Đang khởi động", running: "Đang render", done: "Hoàn tất", error: "Lỗi", stopped: "Đã dừng" };
async function pollRun() {
  let s; try { s = await api("/api/status"); } catch { return; }
  const b = $("#statusBadge"); b.className = "badge " + s.status; b.textContent = LABEL[s.status] || s.status;
  $("#runBtn").disabled = s.running; $("#stopBtn").disabled = !s.running;
  const p = s.progress || {};
  $("#progLabel").textContent = p.video || s.message || "—";
  $("#progCount").textContent = p.total ? `${p.index}/${p.total} · ${p.pct}%` : "";
  $("#progFill").style.width = (p.pct || 0) + "%";
  const log = $("#log"); const bottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  log.textContent = (s.log || []).join("\n"); if (bottom) log.scrollTop = log.scrollHeight;
  const tb = $("#results tbody"); tb.innerHTML = "";
  (s.results || []).forEach((r) => {
    const tr = document.createElement("tr");
    const cls = r.status === "completed" ? "ok" : (r.status === "failed" ? "fail" : "");
    tr.innerHTML = `<td>${esc(r.video)}</td><td class="${cls}">${esc(r.status)}</td><td>${r.speed}</td>` +
      `<td>${esc(r.style)}</td><td>${esc(r.whisper)}</td><td class="out" title="${esc(r.output)}">${esc(r.output)}</td>`;
    tb.appendChild(tr);
  });
  if (!s.running && runTimer && ["done", "error", "stopped"].includes(s.status)) { clearInterval(runTimer); runTimer = null; }
}

// ---------------- wire ----------------
$$(".tab").forEach((t) => t.onclick = () => {
  srcType = t.dataset.src;
  $$(".tab").forEach((x) => x.classList.toggle("active", x === t));
  $$(".tabpane").forEach((p) => p.classList.toggle("hidden", p.dataset.pane !== srcType));
});
$("#connectBtn").onclick = connectAgent;
$("#agentUrl").addEventListener("keydown", (e) => { if (e.key === "Enter") connectAgent(); });
$("#previewBtn").onclick = previewSource;
$("#downloadBtn").onclick = startDownload;
$("#dlStopBtn").onclick = stopDownload;
$("#saveConfig").onclick = saveConfig;
$("#scanBtn").onclick = scan;
$("#runBtn").onclick = startRun;
$("#stopBtn").onclick = stopRun;

$("#agentUrl").value = API_BASE;
checkConnection().then((ok) => { if (ok) loadConfig().then(pollRun); });
setInterval(checkConnection, 8000);
