"""スマホブラウザ（Chrome / Firefox / DuckDuckGo / Safari）向け高速カメラ送信＆診断ログ HTML 定義。"""

from __future__ import annotations

_MOBILE_SENDER_HTML_TEMPLATE = """<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
  <title>Untitled26Dec Camera Bridge</title>
  <style>
    :root {
      --bg: #0c1018;
      --panel: #151c2a;
      --panel-dark: #0a0f18;
      --border: #2a3650;
      --cyan: #3cebff;
      --magenta: #ff4bd7;
      --green: #41eb87;
      --amber: #ffb43c;
      --red: #ff4655;
      --text: #f2f6ff;
      --muted: #98a6c2;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; padding: 14px;
      background: var(--bg); color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      display: flex; flex-direction: column; align-items: center; gap: 12px;
    }
    h1 { margin: 4px 0 0; font-size: 20px; letter-spacing: 2px; }
    .sub { color: var(--muted); font-size: 12px; margin-bottom: 4px; text-align: center; }
    .card {
      width: 100%; max-width: 520px;
      background: var(--panel); border: 1px solid var(--border);
      border-radius: 12px; padding: 12px;
    }
    video {
      width: 100%; border-radius: 8px; background: #000;
      transform: scaleX(-1);
    }
    .row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
    .preset-row {
      display: flex; align-items: center; gap: 6px; margin-top: 8px;
      font-size: 11px; color: var(--muted);
    }
    .preset-row select {
      flex: 1; padding: 6px 8px; border-radius: 6px;
      background: #101725; color: var(--text); border: 1px solid var(--border);
      font-size: 12px;
    }
    button, a.btn-link {
      flex: 1; min-width: 100px; padding: 11px 12px;
      border-radius: 8px; border: 1px solid var(--border);
      background: #202b40; color: var(--text); font-size: 14px; font-weight: 600;
      cursor: pointer; text-align: center; text-decoration: none; display: inline-block;
    }
    button.primary { background: #197a49; border-color: var(--green); }
    button.stop { background: #7f202c; border-color: var(--red); }
    button.small {
      flex: 0 0 auto; min-width: 0; padding: 5px 10px; font-size: 11px; font-weight: 600;
    }
    a.btn-https {
      margin-top: 8px; width: 100%;
      background: #17466b; border-color: var(--cyan); color: #e8faff;
    }
    .status {
      margin-top: 10px; font-size: 13px; color: var(--cyan);
      font-family: ui-monospace, Consolas, monospace;
      word-break: break-word;
    }
    .hint {
      margin-top: 8px; font-size: 11px; color: var(--muted); line-height: 1.5;
    }
    .warn {
      display: none; margin-top: 10px; padding: 10px; border-radius: 8px;
      background: #2c1b22; border: 1px solid var(--red); color: #ffd4d8;
      font-size: 12px; line-height: 1.6; white-space: pre-line;
    }
    .log-box {
      margin-top: 12px; border: 1px solid var(--border); border-radius: 8px;
      background: var(--panel-dark); overflow: hidden;
    }
    .log-header {
      display: flex; align-items: center; justify-content: space-between; gap: 6px;
      padding: 6px 10px; background: #121927; border-bottom: 1px solid var(--border);
      font-size: 11px; color: var(--muted); font-weight: 600;
    }
    .log-actions { display: flex; gap: 6px; }
    .log-body {
      max-height: 175px; overflow-y: auto; padding: 8px 10px;
      font-family: ui-monospace, Consolas, monospace; font-size: 11px; line-height: 1.45;
      white-space: pre-wrap; word-break: break-all;
    }
    .log-line { margin: 0 0 2px; }
    .log-info { color: #b9d7f5; }
    .log-ok { color: var(--green); }
    .log-warn { color: var(--amber); }
    .log-error { color: #ff808b; }
  </style>
</head>
<body data-https-port="__HTTPS_PORT__" data-require-token="__REQUIRE_TOKEN__">
  <h1>Untitled26Dec CAMERA</h1>
  <div class="sub">Pipelined low-latency JPEG streamer (Chrome / Firefox / DuckDuckGo / Safari)</div>

  <noscript>
    <div class="card" style="border-color:#ff4655; color:#ffd4d8; font-size:13px;">
      JavaScript が無効になっています。カメラ送信には JavaScript を有効にしてください。
    </div>
  </noscript>

  <div class="card">
    <video id="preview" autoplay playsinline muted></video>
    <div class="row">
      <button id="startBtn" class="primary">Start Camera</button>
      <button id="flipBtn">Flip Camera</button>
      <button id="stopBtn" class="stop">Stop</button>
    </div>
    <div class="preset-row">
      <label for="qualityPreset">画質 / 速度:</label>
      <select id="qualityPreset">
        <option value="fast">高速優先 (320px / 軽量・トンネル推奨)</option>
        <option value="balanced" selected>バランス (426px / 既定・快適)</option>
        <option value="sharp">高精細 (640px / LAN向け)</option>
      </select>
    </div>
    <div id="status" class="status">Initializing page...</div>
    <div id="warn" class="warn"></div>
    <a id="httpsSwitchLink" class="btn-link btn-https" style="display:none;" href="#">HTTPS 版へ切り替える</a>

    <div class="log-box">
      <div class="log-header">
        <span>CONNECTION &amp; DEBUG LOG</span>
        <div class="log-actions">
          <button id="pingBtn" class="small" type="button">Ping</button>
          <button id="copyLogBtn" class="small" type="button">Copy</button>
          <button id="clearLogBtn" class="small" type="button">Clear</button>
        </div>
      </div>
      <div id="debugLog" class="log-body"></div>
    </div>

    <div id="hint" class="hint">
      Start Camera で PC 側のゲームが自動起動し、Stop で自動終了します。カクつく場合は「高速優先 (320px)」をお試しください。
    </div>
  </div>

  <canvas id="capture" style="display:none;"></canvas>

  <script>
    const video = document.getElementById("preview");
    const canvas = document.getElementById("capture");
    const ctx = canvas.getContext("2d");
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
    let running = false;
    let starting = false;
    let facingMode = "user";
    let sentFrames = 0;
    let clientSeq = 0;
    let inFlight = 0;
    let fpsFrames = 0;
    let lastFpsTime = performance.now();
    let lastStatusRenderAt = 0;
    let lastFrameW = 0;
    let lastFrameH = 0;
    let lastFrameKb = 0;
    let currentFps = 0;
    let wakeLockSentinel = null;
    let usedDataUrlFallback = false;
    let lastUploadErrLogAt = 0;
    const logHistory = [];

    function activePreset() {
      return PRESETS[qualitySelect.value] || PRESETS.balanced;
    }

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
        if (debugLogEl.firstChild) {
          debugLogEl.removeChild(debugLogEl.firstChild);
        }
      }
      const div = document.createElement("div");
      div.className = "log-line log-" + level;
      div.textContent = line;
      debugLogEl.appendChild(div);
      debugLogEl.scrollTop = debugLogEl.scrollHeight;
    }

    function sendJsonPost(path, payloadObj) {
      const headers = { "Content-Type": "application/json" };
      if (authToken) {
        headers["X-Bridge-Token"] = authToken;
      }
      const body = JSON.stringify(payloadObj);
      try {
        const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
        const timer = controller ? setTimeout(() => controller.abort(), 2500) : null;
        return fetch(path, {
          method: "POST",
          headers,
          body,
          keepalive: true,
          signal: controller ? controller.signal : undefined
        }).catch(() => null).finally(() => {
          if (timer !== null) clearTimeout(timer);
        });
      } catch (_) {
        return Promise.resolve(null);
      }
    }

    function sendClientLog(level, eventName, detail) {
      sendJsonPost("/client-log", {
        level: String(level || "info"),
        event: String(eventName || "log"),
        detail: String(detail || "")
      });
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
      if (authToken) {
        headers["X-Bridge-Token"] = authToken;
      }
      const started = performance.now();
      const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
      const timer = controller ? setTimeout(() => controller.abort(), 3000) : null;
      try {
        const resp = await fetch("/health", {
          method: "GET",
          headers,
          cache: "no-store",
          signal: controller ? controller.signal : undefined
        });
        const rtt = Math.round(performance.now() - started);
        if (resp.ok) {
          const data = await resp.json();
          reportEvent("ok", "server_ping", "HTTP " + resp.status + " (" + rtt + "ms, seq=" + data.seq + ")");
          if (!running) {
            statusEl.textContent = "Connected (" + rtt + "ms) — tap \\"Start Camera\\"";
          }
        } else {
          reportEvent("error", "server_ping", "HTTP " + resp.status + " (" + rtt + "ms)");
          if (resp.status === 403) {
            showWarn("認証トークンが無効または不足しています。PC 側の最新 QR コード / フル URL から開き直してください。");
          }
        }
      } catch (err) {
        const msg = (err && err.message) ? err.message : String(err);
        appendLog("error", "server_ping failed: " + msg);
      } finally {
        if (timer !== null) clearTimeout(timer);
      }
    }

    async function requestWakeLock() {
      if (!("wakeLock" in navigator) || !navigator.wakeLock || !navigator.wakeLock.request) {
        return;
      }
      try {
        wakeLockSentinel = await navigator.wakeLock.request("screen");
        appendLog("info", "wakeLock acquired");
      } catch (_) {
        wakeLockSentinel = null;
      }
    }

    async function releaseWakeLock() {
      if (wakeLockSentinel) {
        try {
          await wakeLockSentinel.release();
        } catch (_) {
          // ignore
        }
        wakeLockSentinel = null;
      }
    }

    async function acquireCameraStream(preferredFacing) {
      const p = activePreset();
      const idealW = Math.max(320, p.width);
      const idealH = Math.round(idealW * 9 / 16);
      // Progressive fallback: avoid strict max frameRate constraints that can fail on Firefox/mobile sensors.
      const candidates = [
        {
          label: "ideal-" + idealW + "x" + idealH + "-30fps-" + preferredFacing,
          constraints: {
            video: {
              facingMode: { ideal: preferredFacing },
              width: { ideal: idealW },
              height: { ideal: idealH },
              frameRate: { ideal: 30 }
            },
            audio: false
          }
        },
        {
          label: "facing-" + preferredFacing,
          constraints: {
            video: { facingMode: preferredFacing },
            audio: false
          }
        },
        {
          label: "basic-video-true",
          constraints: {
            video: true,
            audio: false
          }
        }
      ];

      let lastErr = null;
      for (const item of candidates) {
        appendLog("info", "getUserMedia try: " + item.label);
        try {
          const mediaStream = await navigator.mediaDevices.getUserMedia(item.constraints);
          const track = mediaStream.getVideoTracks()[0];
          const settings = (track && typeof track.getSettings === "function") ? track.getSettings() : {};
          reportEvent(
            "ok",
            "camera_acquired",
            item.label + " -> " + (settings.width || "?") + "x" + (settings.height || "?") + " fps=" + (settings.frameRate || "?")
          );
          return mediaStream;
        } catch (err) {
          lastErr = err;
          const errLabel = (err && err.name ? err.name + ": " : "") + (err && err.message ? err.message : String(err));
          reportEvent("warn", "getUserMedia_failed", item.label + " -> " + errLabel);
          if (err && (err.name === "NotAllowedError" || err.name === "SecurityError")) {
            throw err;
          }
        }
      }
      throw lastErr || new Error("カメラデバイスを初期化できませんでした。");
    }

    function formatCameraError(err) {
      const name = (err && err.name) ? err.name : "";
      const detail = (err && err.message) ? err.message : String(err || "unknown");
      if (name === "NotAllowedError" || name === "PermissionDeniedError") {
        return "カメラ権限が拒否されました。ブラウザおよび OS の設定でカメラアクセスを許可して再試行してください。\\n(" + detail + ")";
      }
      if (name === "NotFoundError" || name === "DevicesNotFoundError") {
        return "利用可能なカメラが見つかりませんでした。\\n(" + detail + ")";
      }
      if (name === "NotReadableError" || name === "TrackStartError") {
        return "他のアプリやタブがカメラを使用中です。閉じてから再試行してください。\\n(" + detail + ")";
      }
      if (name === "SecurityError") {
        return "セキュリティ制限によりカメラを起動できませんでした。PC 側で no_camera_tunnel.bat（正規 HTTPS トンネル）を起動してアクセスしてください。\\n(" + detail + ")";
      }
      return "カメラ起動に失敗しました: " + detail;
    }

    async function startCamera(notifyControl = true) {
      if (starting) return;
      starting = true;
      clearWarn();
      stopCamera(false);
      reportEvent("info", "camera_start_requested", "facing=" + facingMode + " preset=" + qualitySelect.value + " secure=" + window.isSecureContext);

      if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        let guidance =
          "このブラウザ環境では HTTP 経由のカメラ起動が制限されています。\\n" +
          "【おすすめ (Firefox / DuckDuckGo / Safari / Chrome 共通)】\\n" +
          "PC 側で no_camera_tunnel.bat（正規 HTTPS トンネル）を起動し、表示された https://... URL（または QR コード）から開いてください。\\n\\n" +
          "【その他】\\n" +
          "・Android USB 接続: adb reverse tcp:8765 tcp:8765 実行後に http://localhost:8765 を開く\\n";
        if (httpsPort) {
          guidance += "・LAN 直結 (Chrome / PC Firefox / Safari 等): 下の「LAN HTTPS 版を開く」ボタンから接続する\\n";
        }
        showWarn(guidance.trim());
        reportEvent(
          "error",
          "getUserMedia_unavailable",
          "protocol=" + window.location.protocol + " isSecureContext=" + window.isSecureContext
        );
        statusEl.textContent = "Error: getUserMedia unavailable (HTTPS/localhost required)";
        starting = false;
        return;
      }

      try {
        stream = await acquireCameraStream(facingMode);
        video.srcObject = stream;
        video.style.transform = facingMode === "user" ? "scaleX(-1)" : "none";
        await video.play();
        reportEvent("ok", "video_playing", "readyState=" + video.readyState + " size=" + video.videoWidth + "x" + video.videoHeight);
        running = true;
        sentFrames = 0;
        fpsFrames = 0;
        lastFpsTime = performance.now();
        lastStatusRenderAt = 0;
        await requestWakeLock();
        if (notifyControl) {
          sendBridgeControl("start");
        }
        statusEl.textContent = "Streaming...";
        starting = false;
        streamLoop();
      } catch (err) {
        const msg = formatCameraError(err);
        showWarn(msg);
        reportEvent("error", "camera_start_error", (err && err.name ? err.name + ": " : "") + (err && err.message ? err.message : String(err)));
        statusEl.textContent = "Camera error";
        starting = false;
      }
    }

    function stopCamera(notifyControl = true) {
      const wasRunning = running;
      running = false;
      if (stream) {
        stream.getTracks().forEach(t => t.stop());
        stream = null;
      }
      video.srcObject = null;
      releaseWakeLock();
      statusEl.textContent = "Stopped";
      if (wasRunning) {
        reportEvent("info", "camera_stopped", "totalFrames=" + sentFrames);
        if (notifyControl) {
          sendBridgeControl("stop");
        }
      }
    }

    function encodeDataUrlFallback(quality) {
      try {
        const dataUrl = canvas.toDataURL("image/jpeg", quality);
        const parts = dataUrl.split(",");
        if (parts.length < 2) return null;
        const bin = atob(parts[1]);
        const arr = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
        return new Blob([arr], { type: "image/jpeg" });
      } catch (_) {
        return null;
      }
    }

    function encodeCanvasJpeg(quality) {
      return new Promise(resolve => {
        if (typeof canvas.toBlob !== "function") {
          resolve(encodeDataUrlFallback(quality));
          return;
        }
        let settled = false;
        const timer = setTimeout(() => {
          if (!settled) {
            settled = true;
            if (!usedDataUrlFallback) {
              usedDataUrlFallback = true;
              reportEvent("warn", "toBlob_timeout", "Falling back to canvas.toDataURL");
            }
            resolve(encodeDataUrlFallback(quality));
          }
        }, 1500);
        try {
          canvas.toBlob(blob => {
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            if (blob) {
              resolve(blob);
            } else {
              if (!usedDataUrlFallback) {
                usedDataUrlFallback = true;
                reportEvent("warn", "toBlob_null", "Falling back to canvas.toDataURL");
              }
              resolve(encodeDataUrlFallback(quality));
            }
          }, "image/jpeg", quality);
        } catch (err) {
          if (!settled) {
            settled = true;
            clearTimeout(timer);
            resolve(encodeDataUrlFallback(quality));
          }
        }
      });
    }

    function dispatchFrameUpload(blob, w, h) {
      clientSeq++;
      const seqId = clientSeq;
      const headers = {
        "Content-Type": "image/jpeg",
        "X-Client-Seq": String(seqId),
        "X-Client-Session": clientSessionId
      };
      if (authToken) {
        headers["X-Bridge-Token"] = authToken;
      }
      const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
      const timer = controller ? setTimeout(() => controller.abort(), 2500) : null;
      inFlight++;
      fetch("/frame", {
        method: "POST",
        headers,
        body: blob,
        signal: controller ? controller.signal : undefined
      }).then(resp => {
        if (resp.status === 403) {
          showWarn("認証トークンが無効または期限切れです。PC 側の最新 URL / QR コードから開き直してください。");
          reportEvent("error", "upload_forbidden", "HTTP 403 from POST /frame");
          stopCamera(false);
          statusEl.textContent = "Error: Invalid session token (403)";
          return;
        }
        if (!resp.ok && resp.status !== 204) {
          throw new Error("HTTP " + resp.status);
        }
        sentFrames++;
        fpsFrames++;
        lastFrameW = w;
        lastFrameH = h;
        lastFrameKb = blob.size / 1024;
        if (sentFrames === 1) {
          reportEvent("ok", "first_frame_sent", w + "x" + h + " (" + lastFrameKb.toFixed(1) + " KB)");
        }
        const now = performance.now();
        if (now - lastFpsTime >= 1000) {
          currentFps = Math.round((fpsFrames * 1000) / (now - lastFpsTime));
          fpsFrames = 0;
          lastFpsTime = now;
        }
        // Throttle DOM updates to ~4Hz to avoid mobile WebView layout stalls
        if (running && now - lastStatusRenderAt >= 250) {
          lastStatusRenderAt = now;
          statusEl.textContent =
            "LIVE " + lastFrameW + "x" + lastFrameH + " | " + currentFps + " FPS | " +
            lastFrameKb.toFixed(1) + " KB | q=" + inFlight;
        }
      }).catch(e => {
        const now = performance.now();
        if (running && now - lastUploadErrLogAt >= 4000) {
          lastUploadErrLogAt = now;
          appendLog("warn", "POST /frame retrying: " + (e && e.message ? e.message : String(e)));
        }
        if (running && now - lastStatusRenderAt >= 250) {
          lastStatusRenderAt = now;
          statusEl.textContent = "Connection retrying...";
        }
      }).finally(() => {
        inFlight = Math.max(0, inFlight - 1);
        if (timer !== null) clearTimeout(timer);
      });
    }

    async function streamLoop() {
      while (running) {
        const preset = activePreset();
        if (inFlight >= preset.maxInFlight) {
          await new Promise(r => setTimeout(r, 12));
          continue;
        }
        const frameStart = performance.now();
        if (video.readyState >= 2 && video.videoWidth > 0) {
          const scale = Math.min(1.0, preset.width / video.videoWidth);
          const w = Math.max(1, Math.round(video.videoWidth * scale));
          const h = Math.max(1, Math.round(video.videoHeight * scale));
          if (canvas.width !== w || canvas.height !== h) {
            canvas.width = w;
            canvas.height = h;
          }
          ctx.drawImage(video, 0, 0, w, h);

          const blob = await encodeCanvasJpeg(preset.quality);
          if (!blob) {
            reportEvent("warn", "encode_failed", "Canvas JPEG encoding returned null; retrying...");
            await new Promise(r => setTimeout(r, 200));
            continue;
          }
          if (running) {
            dispatchFrameUpload(blob, w, h);
          }
          const spent = performance.now() - frameStart;
          const waitMs = Math.max(8, Math.round(preset.minIntervalMs - spent));
          await new Promise(r => setTimeout(r, waitMs));
        } else {
          await new Promise(r => setTimeout(r, 50));
        }
      }
    }

    window.addEventListener("error", ev => {
      reportEvent("error", "js_error", (ev.message || "unknown") + " @" + (ev.lineno || 0));
    });
    window.addEventListener("unhandledrejection", ev => {
      const reason = ev.reason ? (ev.reason.message || String(ev.reason)) : "unknown";
      reportEvent("error", "promise_rejection", reason);
    });
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && running) {
        requestWakeLock();
      }
    });
    window.addEventListener("pagehide", () => stopCamera(true));

    document.getElementById("startBtn").addEventListener("click", () => startCamera(true));
    document.getElementById("stopBtn").addEventListener("click", () => stopCamera(true));
    document.getElementById("flipBtn").addEventListener("click", () => {
      facingMode = facingMode === "user" ? "environment" : "user";
      appendLog("info", "flipCamera -> " + facingMode);
      if (running) startCamera(false);
    });
    qualitySelect.addEventListener("change", () => {
      const p = activePreset();
      reportEvent("info", "preset_changed", qualitySelect.value + " (" + p.width + "px q=" + p.quality + ")");
    });
    document.getElementById("pingBtn").addEventListener("click", pingServer);
    document.getElementById("clearLogBtn").addEventListener("click", () => {
      logHistory.length = 0;
      debugLogEl.textContent = "";
    });
    document.getElementById("copyLogBtn").addEventListener("click", async () => {
      const text = logHistory.join("\\n");
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(text);
          appendLog("ok", "Log copied to clipboard");
        } else {
          appendLog("warn", "Clipboard API unavailable in this browser");
        }
      } catch (err) {
        appendLog("warn", "Copy failed: " + (err && err.message ? err.message : String(err)));
      }
    });

    setupHttpsSwitchBanner();
    reportEvent(
      "info",
      "page_loaded",
      window.location.protocol + "//" + window.location.host +
        " | secure=" + window.isSecureContext +
        " | mediaDevices=" + Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia) +
        " | token=" + (authToken ? "yes" : "no")
    );
    appendLog("info", "UA: " + navigator.userAgent);
    statusEl.textContent = "Ready — tap \\"Start Camera\\"";
    pingServer();
  </script>
</body>
</html>
"""


def render_mobile_sender_html(
    https_port: int | None = None,
    require_token: bool = False,
) -> str:
    """起動モード（LAN HTTPS ポート有無・トークン認証有無）を反映した送信ページ HTML を返す。"""
    port_str = str(https_port) if https_port is not None else ""
    token_str = "true" if require_token else "false"
    return (
        _MOBILE_SENDER_HTML_TEMPLATE.replace("__HTTPS_PORT__", port_str).replace(
            "__REQUIRE_TOKEN__", token_str
        )
    )


# 後方互換性維持用のデフォルト定数
MOBILE_SENDER_HTML = render_mobile_sender_html()
