"""スマホブラウザからカメラ映像を低遅延 JPEG 送信するためのモバイル HTML ページ定義。"""

from __future__ import annotations

MOBILE_SENDER_HTML = """<!doctype html>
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
    .sub { color: var(--muted); font-size: 12px; margin-bottom: 4px; }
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
    button {
      flex: 1; min-width: 110px; padding: 11px 12px;
      border-radius: 8px; border: 1px solid var(--border);
      background: #202b40; color: var(--text); font-size: 14px; font-weight: 600;
      cursor: pointer;
    }
    button.primary { background: #197a49; border-color: var(--green); }
    button.stop { background: #7f202c; border-color: var(--red); }
    .status {
      margin-top: 10px; font-size: 13px; color: var(--cyan);
      font-family: ui-monospace, Consolas, monospace;
    }
    .warn {
      display: none; margin-top: 10px; padding: 10px; border-radius: 8px;
      background: #2c1b22; border: 1px solid var(--red); color: #ffd4d8;
      font-size: 12px; line-height: 1.5;
    }
  </style>
</head>
<body>
  <h1>Untitled26Dec CAMERA</h1>
  <div class="sub">Low-latency JPEG streamer for Untitled26Dec PC</div>

  <div class="card">
    <video id="preview" autoplay playsinline muted></video>
    <div class="row">
      <button id="startBtn" class="primary">Start Camera</button>
      <button id="flipBtn">Flip Camera</button>
      <button id="stopBtn" class="stop">Stop</button>
    </div>
    <div id="status" class="status">Idle — tap "Start Camera"</div>
    <div id="warn" class="warn"></div>
  </div>

  <canvas id="capture" style="display:none;"></canvas>

  <script>
    const video = document.getElementById("preview");
    const canvas = document.getElementById("capture");
    const ctx = canvas.getContext("2d");
    const statusEl = document.getElementById("status");
    const warnEl = document.getElementById("warn");

    let stream = null;
    let running = false;
    let facingMode = "user";
    let sentFrames = 0;
    let fpsFrames = 0;
    let lastFpsTime = performance.now();
    let currentFps = 0;

    function showWarn(msg) {
      warnEl.style.display = "block";
      warnEl.textContent = msg;
    }

    function clearWarn() {
      warnEl.style.display = "none";
      warnEl.textContent = "";
    }

    async function startCamera() {
      clearWarn();
      stopCamera();

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        showWarn(
          "このブラウザ環境では HTTP 経由のカメラ起動が制限されています。" +
          "USB接続 + adb reverse tcp:8765 tcp:8765 で http://localhost:8765 を開くか、" +
          "Chrome の chrome://flags/#unsafely-treat-insecure-origin-as-secure にこのURLを追加してください。"
        );
        statusEl.textContent = "Error: getUserMedia unavailable (HTTPS/localhost required)";
        return;
      }

      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: facingMode },
            width: { ideal: 640 },
            height: { ideal: 360 },
            frameRate: { ideal: 30, max: 30 }
          },
          audio: false
        });
        video.srcObject = stream;
        video.style.transform = facingMode === "user" ? "scaleX(-1)" : "none";
        await video.play();
        running = true;
        statusEl.textContent = "Streaming...";
        streamLoop();
      } catch (err) {
        showWarn("カメラ起動に失敗しました: " + err.message);
        statusEl.textContent = "Camera error";
      }
    }

    function stopCamera() {
      running = false;
      if (stream) {
        stream.getTracks().forEach(t => t.stop());
        stream = null;
      }
      video.srcObject = null;
      statusEl.textContent = "Stopped";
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

          const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", jpegQuality));
          if (blob && running) {
            try {
              await fetch("/frame", {
                method: "POST",
                headers: { "Content-Type": "image/jpeg" },
                body: blob
              });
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

    document.getElementById("startBtn").addEventListener("click", startCamera);
    document.getElementById("stopBtn").addEventListener("click", stopCamera);
    document.getElementById("flipBtn").addEventListener("click", () => {
      facingMode = facingMode === "user" ? "environment" : "user";
      if (running) startCamera();
    });
  </script>
</body>
</html>
"""
