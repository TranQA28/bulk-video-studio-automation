"use strict";
const $ = (s) => document.querySelector(s);

// API base: empty = same-origin (local web.py / .exe). When this page is served
// from GitHub Pages (or file://), default to the local agent and let the user
// override it (stored in localStorage).
const servedRemotely = location.protocol === "file:" || /github\.io$/.test(location.hostname) || location.hostname === "github.com";
let API_BASE = localStorage.getItem("agentUrl") || (servedRemotely ? "http://127.0.0.1:8787" : "");

const api = async (url, opts) => (await fetch(API_BASE + url, opts)).json();
const post = (url, body) =>
  api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });

async function checkConnection() {
  const dot = $("#connDot");
  try {
    const r = await fetch(API_BASE + "/api/health", { cache: "no-store" });
    const ok = r.ok;
    dot.className = "dot " + (ok ? "on" : "off");
    $("#agentBanner").classList.toggle("hidden", ok);
    return ok;
  } catch {
    dot.className = "dot off";
    $("#agentBanner").classList.remove("hidden");
    return false;
  }
}

async function connectAgent() {
  const val = $("#agentUrl").value.trim().replace(/\/+$/, "");
  API_BASE = val;
  localStorage.setItem("agentUrl", val);
  if (await checkConnection()) {
    await loadConfig();
    poll();
  }
}

const STATUS_LABEL = {
  idle: "Sẵn sàng", preparing: "Đang khởi động", running: "Đang render",
  done: "Hoàn tất", error: "Lỗi", stopped: "Đã dừng",
};

let pollTimer = null;

// ---------- config ----------
async function loadConfig() {
  const cfg = await api("/api/config");
  document.querySelectorAll("[data-key]").forEach((el) => {
    const k = el.dataset.key;
    if (!(k in cfg)) return;
    let v = cfg[k];
    if (Array.isArray(v)) v = v.join(", ");
    if (el.type === "checkbox") el.checked = !!v;
    else el.value = v;
  });
}

async function saveConfig() {
  const patch = {};
  document.querySelectorAll("[data-key]").forEach((el) => {
    patch[el.dataset.key] = el.type === "checkbox" ? el.checked : el.value;
  });
  const r = await post("/api/config", patch);
  const msg = $("#configMsg");
  msg.textContent = r.ok ? "✓ Đã lưu" : "✗ Lỗi lưu";
  msg.style.color = r.ok ? "var(--green)" : "var(--red)";
  setTimeout(() => (msg.textContent = ""), 2500);
}

// ---------- scan ----------
async function scan() {
  const input = $('[data-key="input_folder"]').value;
  const r = await api("/api/scan?input=" + encodeURIComponent(input));
  $("#scanResult").textContent = r.error
    ? "⚠ " + r.error
    : `Tìm thấy ${r.count} video` + (r.count ? ": " + r.videos.slice(0, 4).join(", ") + (r.count > 4 ? "…" : "") : "");
}

// ---------- run ----------
async function startRun() {
  await saveConfig();
  const r = await post("/api/run", { test_mode: $("#testMode").checked });
  if (!r.ok) { alert(r.error || "Không khởi động được"); return; }
  startPolling();
}
async function stopRun() { await post("/api/stop", {}); }

function startPolling() {
  if (pollTimer) clearInterval(pollTimer);
  poll();
  pollTimer = setInterval(poll, 1500);
}

async function poll() {
  let s;
  try { s = await api("/api/status"); } catch { return; }
  // status badge
  const badge = $("#statusBadge");
  badge.className = "badge " + s.status;
  badge.textContent = STATUS_LABEL[s.status] || s.status;
  // buttons
  $("#runBtn").disabled = s.running;
  $("#stopBtn").disabled = !s.running;
  // progress
  const p = s.progress || {};
  $("#progLabel").textContent = p.video ? p.video : (s.message || "—");
  $("#progCount").textContent = p.total ? `${p.index}/${p.total} · ${p.pct}%` : "";
  $("#progFill").style.width = (p.pct || 0) + "%";
  // log
  const log = $("#log");
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  log.textContent = (s.log || []).join("\n");
  if (atBottom) log.scrollTop = log.scrollHeight;
  // results
  const tb = $("#results tbody");
  tb.innerHTML = "";
  (s.results || []).forEach((r) => {
    const tr = document.createElement("tr");
    const okCls = r.status === "completed" ? "ok" : (r.status === "failed" ? "fail" : "");
    tr.innerHTML =
      `<td>${esc(r.video)}</td><td class="${okCls}">${esc(r.status)}</td>` +
      `<td>${r.speed}</td><td>${esc(r.style)}</td><td>${esc(r.whisper)}</td>` +
      `<td class="out" title="${esc(r.output)}">${esc(r.output)}</td>`;
    tb.appendChild(tr);
  });
  // stop polling when finished
  if (!s.running && pollTimer && (s.status === "done" || s.status === "error" || s.status === "stopped")) {
    clearInterval(pollTimer); pollTimer = null;
  }
}

function esc(s) { return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

// ---------- wire ----------
$("#saveConfig").onclick = saveConfig;
$("#scanBtn").onclick = scan;
$("#runBtn").onclick = startRun;
$("#stopBtn").onclick = stopRun;
$("#connectBtn").onclick = connectAgent;
$("#agentUrl").addEventListener("keydown", (e) => { if (e.key === "Enter") connectAgent(); });

// init
$("#agentUrl").value = API_BASE;
checkConnection().then((ok) => { if (ok) loadConfig().then(poll); });
setInterval(checkConnection, 8000);
