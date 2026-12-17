    const video = document.getElementById("preview");
    const canvas = document.getElementById("capture");
    // willReadFrequently avoids slow GPU->CPU glReadPixels stalls on Android WebView / Chrome / DuckDuckGo
    const ctx = canvas.getContext("2d", { willReadFrequently: true, alpha: false }) || canvas.getContext("2d");
    const statusEl = document.getElementById("status");
    const warnEl = document.getElementById("warn");
    const debugLogEl = document.getElementById("debugLog");
    const qualitySelect = document.getElementById("qualityPreset");
    const httpsSwitchLink = document.getElementById("httpsSwitchLink");
    const httpsPort = document.body.dataset.httpsPort || "";
    const authToken = new URLSearchParams(window.location.search).get("token") || "";
    const clientSessionId = Math.random().toString(36).slice(2, 10);

    const PRESETS = {
      fast:     { width: 320, quality: 0.45, maxInFlight: 3, minIntervalMs: 30 },
      balanced: { width: 426, quality: 0.50, maxInFlight: 3, minIntervalMs: 33 },
      sharp:    { width: 640, quality: 0.65, maxInFlight: 2, minIntervalMs: 33 }
    };

    let stream = null;
    let ws = null;
    let wsReconnectTimer = null;
    let running = false;
    let starting = false;
    let facingMode = "user";
    let sentFrames = 0;
    let clientSeq = 0;
    let inFlight = 0;
    let fpsFrames = 0;
    let lastFpsTime = performance.now();
    let lastStatusRenderAt = 0;
    let lastPerfReportAt = 0;
    let perfDrawSum = 0;
    let perfEncSum = 0;
    let perfCount = 0;
    let lastFrameW = 0;
    let lastFrameH = 0;
    let lastFrameKb = 0;
    let currentFps = 0;
    let wakeLockSentinel = null;
    let usedDataUrlFallback = false;
    let slowToBlobStreak = 0;
    let lastUploadErrLogAt = 0;
    const logHistory = [];

    function activePreset() { return PRESETS[qualitySelect.value] || PRESETS.balanced; }

    function nowStamp() {
      const d = new Date();
      const pad = n => String(n).padStart(2, "0");
      return pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds());
    }

    function appendLog(level, message) {
      const line = "[" + nowStamp() + "] [" + level.toUpperCase() + "] " + message;
      logHistory.push(line);
      if (logHistory.length > 80) {
        logHistory.shift();
        if (debugLogEl.firstChild) debugLogEl.removeChild(debugLogEl.firstChild);
      }
      const div = document.createElement("div");
      div.className = "log-line log-" + level;
      div.textContent = line;
      debugLogEl.appendChild(div);
      debugLogEl.scrollTop = debugLogEl.scrollHeight;
    }

    function sendJsonPost(path, payloadObj) {
      const headers = { "Content-Type": "application/json" };
      if (authToken) headers["X-Bridge-Token"] = authToken;
      const body = JSON.stringify(payloadObj);
      try {
        const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
        const timer = controller ? setTimeout(() => controller.abort(), 2500) : null;
        const opts = { method: "POST", headers, body, keepalive: true, signal: controller ? controller.signal : undefined };
        return fetch(path, opts).catch(() => null).finally(() => { if (timer !== null) clearTimeout(timer); });
      } catch (_) {
        return Promise.resolve(null);
      }
    }

    function sendClientLog(level, eventName, detail) {
      const payload = { level: String(level || "info"), event: String(eventName || "log"), detail: String(detail || "") };
      sendJsonPost("/client-log", payload);
    }

    function sendBridgeControl(action) {
      appendLog("info", "control -> PC: " + action);
      return sendJsonPost("/control", { action: String(action) });
    }

    function reportEvent(level, eventName, detail) {
      appendLog(level, eventName + ": " + detail);
      sendClientLog(level, eventName, detail);
    }

    function showWarn(msg) {
      warnEl.style.display = "block";
      warnEl.textContent = msg;
    }

    function clearWarn() {
      warnEl.style.display = "none";
      warnEl.textContent = "";
    }

    function setupHttpsSwitchBanner() {
      if (window.location.protocol === "http:" && httpsPort && window.location.hostname !== "localhost" && window.location.hostname !== "127.0.0.1") {
        const targetUrl = "https://" + window.location.hostname + ":" + httpsPort + window.location.pathname + window.location.search;
        httpsSwitchLink.href = targetUrl;
        httpsSwitchLink.textContent = "LAN HTTPS 版を開く (" + targetUrl + ")";
        httpsSwitchLink.style.display = "block";
      }
    }

    async function pingServer() {
      const headers = {};
      if (authToken) headers["X-Bridge-Token"] = authToken;
      const started = performance.now();
      const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
      const timer = controller ? setTimeout(() => controller.abort(), 3000) : null;
      try {
        const opts = { method: "GET", headers, cache: "no-store", signal: controller ? controller.signal : undefined };
        const resp = await fetch("/health", opts);
        const rtt = Math.round(performance.now() - started);
        if (resp.ok) {
          const data = await resp.json();
          reportEvent("ok", "server_ping", "HTTP " + resp.status + " (" + rtt + "ms, seq=" + data.seq + ")");
          if (!running) statusEl.textContent = "Connected (" + rtt + "ms) — tap \"Start Camera\"";
        } else {
          reportEvent("error", "server_ping", "HTTP " + resp.status + " (" + rtt + "ms)");
          if (resp.status === 403) showWarn("認証トークンが無効または不足しています。PC 側の最新 QR コード / フル URL から開き直してください。");
        }
      } catch (err) {
        const msg = (err && err.message) ? err.message : String(err);
        appendLog("error", "server_ping failed: " + msg);
      } finally {
        if (timer !== null) clearTimeout(timer);
      }
    }

    async function requestWakeLock() {
      if (!("wakeLock" in navigator) || !navigator.wakeLock || !navigator.wakeLock.request) return;
      try {
        wakeLockSentinel = await navigator.wakeLock.request("screen");
        appendLog("info", "wakeLock acquired");
      } catch (_) {
        wakeLockSentinel = null;
      }
    }

    async function releaseWakeLock() {
      if (!wakeLockSentinel) return;
      try { await wakeLockSentinel.release(); } catch (_) {}
      wakeLockSentinel = null;
    }
