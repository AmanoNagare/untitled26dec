"""スマホブラウザ（Chrome / Firefox / DuckDuckGo / Safari）向けカメラ送信 HTML 定義。"""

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
    button, a.btn-link {
      flex: 1; min-width: 110px; padding: 11px 12px;
      border-radius: 8px; border: 1px solid var(--border);
      background: #202b40; color: var(--text); font-size: 14px; font-weight: 600;
      cursor: pointer; text-align: center; text-decoration: none; display: inline-block;
    }
    button.primary { background: #197a49; border-color: var(--green); }
    button.stop { background: #7f202c; border-color: var(--red); }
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
  </style>
</head>
<body data-https-port="__HTTPS_PORT__" data-require-token="__REQUIRE_TOKEN__">
  <h1>Untitled26Dec CAMERA</h1>
  <div class="sub">Low-latency JPEG streamer for Untitled26Dec PC (Chrome / Firefox / DuckDuckGo / Safari)</div>

  <div class="card">
    <video id="preview" autoplay playsinline muted></video>
    <div class="row">
      <button id="startBtn" class="primary">Start Camera</button>
      <button id="flipBtn">Flip Camera</button>
      <button id="stopBtn" class="stop">Stop</button>
    </div>
    <div id="status" class="status">Idle — tap "Start Camera"</div>
    <div id="warn" class="warn"></div>
    <a id="httpsSwitchLink" class="btn-link btn-https" style="display:none;" href="#">HTTPS 版へ切り替える</a>
    <div id="hint" class="hint">
      Firefox / DuckDuckGo では正規 HTTPS トンネル（PC側: no_camera_tunnel.bat）または USB接続 (adb reverse) の利用が最も安定します。
    </div>
  </div>

  <canvas id="capture" style="display:none;"></canvas>

  <script>
    const video = document.getElementById("preview");
    const canvas = document.getElementById("capture");
    const ctx = canvas.getContext("2d");
    const statusEl = document.getElementById("status");
    const warnEl = document.getElementById("warn");
    const httpsSwitchLink = document.getElementById("httpsSwitchLink");
    const httpsPort = document.body.dataset.httpsPort || "";
    const authToken = new URLSearchParams(window.location.search).get("token") || "";

    let stream = null;
    let running = false;
    let starting = false;
    let facingMode = "user";
    let sentFrames = 0;
    let fpsFrames = 0;
    let lastFpsTime = performance.now();
    let currentFps = 0;
    let wakeLockSentinel = null;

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

    async function requestWakeLock() {
      if (!("wakeLock" in navigator) || !navigator.wakeLock || !navigator.wakeLock.request) {
        return;
      }
      try {
        wakeLockSentinel = await navigator.wakeLock.request("screen");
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
      // Progressive fallback: avoid strict max frameRate constraints that can fail on Firefox/mobile sensors.
      const candidates = [
        {
          video: {
            facingMode: { ideal: preferredFacing },
            width: { ideal: 640 },
            height: { ideal: 360 },
            frameRate: { ideal: 30 }
          },
          audio: false
        },
        {
          video: { facingMode: preferredFacing },
          audio: false
        },
        {
          video: true,
          audio: false
        }
      ];

      let lastErr = null;
      for (const constraints of candidates) {
        try {
          return await navigator.mediaDevices.getUserMedia(constraints);
        } catch (err) {
          lastErr = err;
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
        return "カメラ権限が拒否されました。ブラウザおよび OS の設定でカメラアクセスを許可して再試行してください。\n(" + detail + ")";
      }
      if (name === "NotFoundError" || name === "DevicesNotFoundError") {
        return "利用可能なカメラが見つかりませんでした。\n(" + detail + ")";
      }
      if (name === "NotReadableError" || name === "TrackStartError") {
        return "他のアプリやタブがカメラを使用中です。閉じてから再試行してください。\n(" + detail + ")";
      }
      if (name === "SecurityError") {
        return "セキュリティ制限によりカメラを起動できませんでした。PC 側で no_camera_tunnel.bat（正規 HTTPS トンネル）を起動してアクセスしてください。\n(" + detail + ")";
      }
      return "カメラ起動に失敗しました: " + detail;
    }

    async function startCamera() {
      if (starting) return;
      starting = true;
      clearWarn();
      stopCamera();

      if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        let guidance =
          "このブラウザ環境では HTTP 経由のカメラ起動が制限されています。\n" +
          "【おすすめ (Firefox / DuckDuckGo / Safari / Chrome 共通)】\n" +
          "PC 側で no_camera_tunnel.bat（正規 HTTPS トンネル）を起動し、表示された https://... URL（または QR コード）から開いてください。\n\n" +
          "【その他】\n" +
          "・Android USB 接続: adb reverse tcp:8765 tcp:8765 実行後に http://localhost:8765 を開く\n";
        if (httpsPort) {
          guidance += "・LAN 直結 (Chrome / PC Firefox / Safari 等): 下の「LAN HTTPS 版を開く」ボタンから接続する\n";
        }
        showWarn(guidance.trim());
        statusEl.textContent = "Error: getUserMedia unavailable (HTTPS/localhost required)";
        starting = false;
        return;
      }

      try {
        stream = await acquireCameraStream(facingMode);
        video.srcObject = stream;
        video.style.transform = facingMode === "user" ? "scaleX(-1)" : "none";
        await video.play();
        running = true;
        await requestWakeLock();
        statusEl.textContent = "Streaming...";
        starting = false;
        streamLoop();
      } catch (err) {
        showWarn(formatCameraError(err));
        statusEl.textContent = "Camera error";
        starting = false;
      }
    }

    function stopCamera() {
      running = false;
      if (stream) {
        stream.getTracks().forEach(t => t.stop());
        stream = null;
      }
      video.srcObject = null;
      releaseWakeLock();
      statusEl.textContent = "Stopped";
    }

    function encodeCanvasJpeg(quality) {
      return new Promise(resolve => {
        if (typeof canvas.toBlob === "function") {
          canvas.toBlob(blob => resolve(blob), "image/jpeg", quality);
          return;
        }
        try {
          const dataUrl = canvas.toDataURL("image/jpeg", quality);
          const bin = atob(dataUrl.split(",")[1]);
          const arr = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
          resolve(new Blob([arr], { type: "image/jpeg" }));
        } catch (_) {
          resolve(null);
        }
      });
    }

    async function postFrame(blob) {
      const headers = { "Content-Type": "image/jpeg" };
      if (authToken) {
        headers["X-Bridge-Token"] = authToken;
      }
      const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
      const timer = controller ? setTimeout(() => controller.abort(), 2500) : null;
      try {
        return await fetch("/frame", {
          method: "POST",
          headers,
          body: blob,
          signal: controller ? controller.signal : undefined
        });
      } finally {
        if (timer !== null) clearTimeout(timer);
      }
    }

    async function streamLoop() {
      const targetWidth = 640;
      const jpegQuality = 0.70;

      while (running) {
        if (video.readyState >= 2 && video.videoWidth > 0) {
          const scale = Math.min(1.0, targetWidth / video.videoWidth);
          const w = Math.max(1, Math.round(video.videoWidth * scale));
          const h = Math.max(1, Math.round(video.videoHeight * scale));
          if (canvas.width !== w || canvas.height !== h) {
            canvas.width = w;
            canvas.height = h;
          }
          ctx.drawImage(video, 0, 0, w, h);

          const blob = await encodeCanvasJpeg(jpegQuality);
          if (blob && running) {
            try {
              const resp = await postFrame(blob);
              if (resp.status === 403) {
                showWarn("認証トークンが無効または期限切れです。PC 側の最新 URL / QR コードから開き直してください。");
                stopCamera();
                statusEl.textContent = "Error: Invalid session token (403)";
                return;
              }
              if (!resp.ok && resp.status !== 204) {
                throw new Error("HTTP " + resp.status);
              }
              sentFrames++;
              fpsFrames++;
              const now = performance.now();
              if (now - lastFpsTime >= 1000) {
                currentFps = Math.round((fpsFrames * 1000) / (now - lastFpsTime));
                fpsFrames = 0;
                lastFpsTime = now;
              }
              statusEl.textContent = `LIVE ${w}x${h} | ${currentFps} FPS | frames: ${sentFrames}`;
            } catch (e) {
              statusEl.textContent = "Connection retrying...";
              await new Promise(r => setTimeout(r, 300));
            }
          }
        } else {
          await new Promise(r => setTimeout(r, 40));
        }
      }
    }

    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && running) {
        requestWakeLock();
      }
    });
    window.addEventListener("pagehide", stopCamera);

    document.getElementById("startBtn").addEventListener("click", startCamera);
    document.getElementById("stopBtn").addEventListener("click", stopCamera);
    document.getElementById("flipBtn").addEventListener("click", () => {
      facingMode = facingMode === "user" ? "environment" : "user";
      if (running) startCamera();
    });

    setupHttpsSwitchBanner();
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
