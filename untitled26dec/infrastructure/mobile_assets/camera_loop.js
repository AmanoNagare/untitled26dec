    async function acquireCameraStream(preferredFacing) {
      const p = activePreset();
      const idealW = Math.max(320, p.width);
      const idealH = Math.round(idealW * 9 / 16);
      const candidates = [
        { label: "ideal-" + idealW + "x" + idealH + "-30fps-" + preferredFacing, constraints: { video: { facingMode: { ideal: preferredFacing }, width: { ideal: idealW }, height: { ideal: idealH }, frameRate: { ideal: 30 } }, audio: false } },
        { label: "facing-" + preferredFacing, constraints: { video: { facingMode: preferredFacing }, audio: false } },
        { label: "basic-video-true", constraints: { video: true, audio: false } }
      ];
      let lastErr = null;
      for (const item of candidates) {
        appendLog("info", "getUserMedia try: " + item.label);
        try {
          const mediaStream = await navigator.mediaDevices.getUserMedia(item.constraints);
          const track = mediaStream.getVideoTracks()[0];
          const settings = (track && typeof track.getSettings === "function") ? track.getSettings() : {};
          const detail = item.label + " -> " + (settings.width || "?") + "x" + (settings.height || "?") + " fps=" + (settings.frameRate || "?");
          reportEvent("ok", "camera_acquired", detail);
          return mediaStream;
        } catch (err) {
          lastErr = err;
          const errLabel = (err && err.name ? err.name + ": " : "") + (err && err.message ? err.message : String(err));
          reportEvent("warn", "getUserMedia_failed", item.label + " -> " + errLabel);
          if (err && (err.name === "NotAllowedError" || err.name === "SecurityError")) throw err;
        }
      }
      throw lastErr || new Error("カメラデバイスを初期化できませんでした。");
    }

    function formatCameraError(err) {
      const name = (err && err.name) ? err.name : "";
      const detail = (err && err.message) ? err.message : String(err || "unknown");
      if (name === "NotAllowedError" || name === "PermissionDeniedError") return "カメラ権限が拒否されました。ブラウザおよび OS の設定でカメラアクセスを許可して再試行してください。\n(" + detail + ")";
      if (name === "NotFoundError" || name === "DevicesNotFoundError") return "利用可能なカメラが見つかりませんでした。\n(" + detail + ")";
      if (name === "NotReadableError" || name === "TrackStartError") return "他のアプリやタブがカメラを使用中です。閉じてから再試行してください。\n(" + detail + ")";
      if (name === "SecurityError") return "セキュリティ制限によりカメラを起動できませんでした。PC 側で no_camera_tunnel.bat（正規 HTTPS トンネル）を起動してアクセスしてください。\n(" + detail + ")";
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
          "このブラウザ環境では HTTP 経由のカメラ起動が制限されています。\n" +
          "【おすすめ (Firefox / DuckDuckGo / Safari / Chrome 共通)】\n" +
          "PC 側で no_camera_tunnel.bat（正規 HTTPS トンネル）を起動し、表示された https://... URL（または QR コード）から開いてください。\n\n" +
          "【その他】\n" +
          "・Android USB 接続: adb reverse tcp:8765 tcp:8765 実行後に http://localhost:8765 を開く\n";
        if (httpsPort) guidance += "・LAN 直結 (Chrome / PC Firefox / Safari 等): 下の「LAN HTTPS 版を開く」ボタンから接続する\n";
        showWarn(guidance.trim());
        reportEvent("error", "getUserMedia_unavailable", "protocol=" + window.location.protocol + " isSecureContext=" + window.isSecureContext);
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
        sentFrames = fpsFrames = perfDrawSum = perfEncSum = perfCount = lastStatusRenderAt = 0;
        lastFpsTime = lastPerfReportAt = performance.now();
        openWebSocket();
        await requestWakeLock();
        if (notifyControl) sendBridgeControl("start");
        statusEl.textContent = "Streaming...";
        starting = false;
        streamLoop();
      } catch (err) {
        showWarn(formatCameraError(err));
        reportEvent("error", "camera_start_error", (err && err.name ? err.name + ": " : "") + (err && err.message ? err.message : String(err)));
        statusEl.textContent = "Camera error";
        starting = false;
      }
    }

    function stopCamera(notifyControl = true) {
      const wasRunning = running;
      running = false;
      closeWebSocket();
      if (stream) {
        stream.getTracks().forEach(t => t.stop());
        stream = null;
      }
      video.srcObject = null;
      releaseWakeLock();
      statusEl.textContent = "Stopped";
      if (wasRunning) {
        reportEvent("info", "camera_stopped", "totalFrames=" + sentFrames);
        if (notifyControl) sendBridgeControl("stop");
      }
    }

    async function streamLoop() {
      while (running) {
        const preset = activePreset();
        const wsReady = ws !== null && ws.readyState === WebSocket.OPEN;
        if (wsReady) {
          if (ws.bufferedAmount > 65536) { await new Promise(r => setTimeout(r, 12)); continue; }
        } else if (inFlight >= preset.maxInFlight) {
          await new Promise(r => setTimeout(r, 12));
          continue;
        }
        const frameStart = performance.now();
        if (video.readyState >= 2 && video.videoWidth > 0) {
          const scale = Math.min(1.0, preset.width / video.videoWidth);
          const w = Math.max(1, Math.round(video.videoWidth * scale));
          const h = Math.max(1, Math.round(video.videoHeight * scale));
          if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
          const tDraw0 = performance.now();
          ctx.drawImage(video, 0, 0, w, h);
          const tDraw1 = performance.now();
          const payload = await encodeCanvasFrame(preset.quality);
          const tEnc1 = performance.now();
          perfDrawSum += (tDraw1 - tDraw0);
          perfEncSum += (tEnc1 - tDraw1);
          perfCount++;
          if (!payload) {
            reportEvent("warn", "encode_failed", "Canvas JPEG encoding returned null; retrying...");
            await new Promise(r => setTimeout(r, 200));
            continue;
          }
          if (running) {
            if (ws !== null && ws.readyState === WebSocket.OPEN) {
              try {
                const byteLen = payload instanceof Blob ? payload.size : payload.byteLength;
                ws.send(payload);
                recordFrameSent(w, h, byteLen, "WS");
              } catch (_) {
                appendLog("warn", "ws.send failed; falling back to HTTP");
                dispatchFrameHttp(payload, w, h);
              }
            } else {
              dispatchFrameHttp(payload, w, h);
            }
          }
          const waitMs = Math.max(6, Math.round(preset.minIntervalMs - (performance.now() - frameStart)));
          await new Promise(r => setTimeout(r, waitMs));
        } else {
          await new Promise(r => setTimeout(r, 50));
        }
      }
    }

    window.addEventListener("error", ev => { reportEvent("error", "js_error", (ev.message || "unknown") + " @" + (ev.lineno || 0)); });
    window.addEventListener("unhandledrejection", ev => { reportEvent("error", "promise_rejection", ev.reason ? (ev.reason.message || String(ev.reason)) : "unknown"); });
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && running) requestWakeLock(); });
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
    document.getElementById("clearLogBtn").addEventListener("click", () => { logHistory.length = 0; debugLogEl.textContent = ""; });
    document.getElementById("copyLogBtn").addEventListener("click", async () => {
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(logHistory.join("\n"));
          appendLog("ok", "Log copied to clipboard");
        } else {
          appendLog("warn", "Clipboard API unavailable in this browser");
        }
      } catch (err) {
        appendLog("warn", "Copy failed: " + (err && err.message ? err.message : String(err)));
      }
    });

    setupHttpsSwitchBanner();
    const loadInfo = window.location.protocol + "//" + window.location.host + " | secure=" + window.isSecureContext + " | mediaDevices=" + Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia) + " | token=" + (authToken ? "yes" : "no");
    reportEvent("info", "page_loaded", loadInfo);
    appendLog("info", "UA: " + navigator.userAgent);
    statusEl.textContent = "Ready — tap \"Start Camera\"";
    pingServer();
