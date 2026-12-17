    function closeWebSocket() {
      if (wsReconnectTimer !== null) {
        clearTimeout(wsReconnectTimer);
        wsReconnectTimer = null;
      }
      if (ws) {
        try {
          ws.onopen = ws.onclose = ws.onerror = null;
          ws.close();
        } catch (_) {}
        ws = null;
      }
    }

    function openWebSocket() {
      closeWebSocket();
      if (typeof WebSocket === "undefined") {
        appendLog("warn", "WebSocket unavailable; using HTTP fallback");
        return;
      }
      const wsProto = window.location.protocol === "https:" ? "wss://" : "ws://";
      const tokenQuery = authToken ? "?token=" + encodeURIComponent(authToken) : "";
      const wsUrl = wsProto + window.location.host + "/ws" + tokenQuery;
      try {
        const sock = new WebSocket(wsUrl);
        sock.binaryType = "arraybuffer";
        ws = sock;
        sock.onopen = () => { reportEvent("ok", "ws_connected", wsProto + window.location.host + "/ws"); };
        sock.onerror = () => { appendLog("warn", "WebSocket error; falling back to HTTP while retrying"); };
        sock.onclose = ev => {
          if (ws === sock) ws = null;
          if (running) {
            appendLog("warn", "WebSocket closed (code=" + ev.code + "); HTTP fallback active");
            wsReconnectTimer = setTimeout(() => {
              wsReconnectTimer = null;
              if (running) openWebSocket();
            }, 4000);
          }
        };
      } catch (err) {
        appendLog("warn", "WebSocket init failed: " + (err && err.message ? err.message : String(err)));
        ws = null;
      }
    }

    function encodeDataUrlBytes(quality) {
      try {
        const dataUrl = canvas.toDataURL("image/jpeg", quality);
        const parts = dataUrl.split(",");
        if (parts.length < 2) return null;
        const bin = atob(parts[1]);
        const arr = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
        return arr;
      } catch (_) {
        return null;
      }
    }

    function encodeCanvasFrame(quality) {
      if (usedDataUrlFallback || typeof canvas.toBlob !== "function") return Promise.resolve(encodeDataUrlBytes(quality));
      return new Promise(resolve => {
        const t0 = performance.now();
        let settled = false;
        const timer = setTimeout(() => {
          if (!settled) {
            settled = true;
            usedDataUrlFallback = true;
            reportEvent("warn", "toBlob_timeout", "Switched permanently to canvas.toDataURL");
            resolve(encodeDataUrlBytes(quality));
          }
        }, 600);
        try {
          canvas.toBlob(blob => {
            if (settled) return;
            settled = true;
            clearTimeout(timer);
            const dur = performance.now() - t0;
            if (!blob) {
              usedDataUrlFallback = true;
              reportEvent("warn", "toBlob_null", "Switched permanently to canvas.toDataURL");
              resolve(encodeDataUrlBytes(quality));
              return;
            }
            if (dur > 120) {
              slowToBlobStreak++;
              if (slowToBlobStreak >= 2) {
                usedDataUrlFallback = true;
                reportEvent("warn", "toBlob_slow", "toBlob took " + Math.round(dur) + "ms; switching to toDataURL");
              }
            } else {
              slowToBlobStreak = 0;
            }
            resolve(blob);
          }, "image/jpeg", quality);
        } catch (_) {
          if (!settled) {
            settled = true;
            clearTimeout(timer);
            usedDataUrlFallback = true;
            resolve(encodeDataUrlBytes(quality));
          }
        }
      });
    }

    function recordFrameSent(w, h, byteLen, modeLabel) {
      sentFrames++;
      fpsFrames++;
      lastFrameW = w;
      lastFrameH = h;
      lastFrameKb = byteLen / 1024;
      if (sentFrames === 1) reportEvent("ok", "first_frame_sent", modeLabel + " " + w + "x" + h + " (" + lastFrameKb.toFixed(1) + " KB)");
      const now = performance.now();
      if (now - lastFpsTime >= 1000) {
        currentFps = Math.round((fpsFrames * 1000) / (now - lastFpsTime));
        fpsFrames = 0;
        lastFpsTime = now;
      }
      if (running && now - lastStatusRenderAt >= 250) {
        lastStatusRenderAt = now;
        const encAvg = perfCount > 0 ? Math.round(perfEncSum / perfCount) : 0;
        statusEl.textContent = "LIVE [" + modeLabel + "] " + lastFrameW + "x" + lastFrameH + " | " + currentFps + " FPS | " + lastFrameKb.toFixed(1) + " KB | enc=" + encAvg + "ms";
      }
      if (running && now - lastPerfReportAt >= 5000 && perfCount > 0) {
        const drawAvg = (perfDrawSum / perfCount).toFixed(1);
        const encAvg = (perfEncSum / perfCount).toFixed(1);
        const wsBufKb = ws ? (ws.bufferedAmount / 1024).toFixed(1) : "n/a";
        const encKind = usedDataUrlFallback ? "toDataURL" : "toBlob";
        const perfDetail = "mode=" + modeLabel + " fps=" + currentFps + " draw=" + drawAvg + "ms enc=" + encAvg + "ms(" + encKind + ") kb=" + lastFrameKb.toFixed(1) + " ws_buf=" + wsBufKb + "KB";
        reportEvent("info", "perf", perfDetail);
        perfDrawSum = 0;
        perfEncSum = 0;
        perfCount = 0;
        lastPerfReportAt = now;
      }
    }

    function dispatchFrameHttp(payload, w, h) {
      const blob = payload instanceof Blob ? payload : new Blob([payload], { type: "image/jpeg" });
      clientSeq++;
      const headers = { "Content-Type": "image/jpeg", "X-Client-Seq": String(clientSeq), "X-Client-Session": clientSessionId };
      if (authToken) headers["X-Bridge-Token"] = authToken;
      const controller = typeof AbortController !== "undefined" ? new AbortController() : null;
      const timer = controller ? setTimeout(() => controller.abort(), 2500) : null;
      inFlight++;
      const opts = { method: "POST", headers, body: blob, signal: controller ? controller.signal : undefined };
      fetch("/frame", opts).then(resp => {
        if (resp.status === 403) {
          showWarn("認証トークンが無効または期限切れです。PC 側の最新 URL / QR コードから開き直してください。");
          reportEvent("error", "upload_forbidden", "HTTP 403 from POST /frame");
          stopCamera(false);
          statusEl.textContent = "Error: Invalid session token (403)";
          return;
        }
        if (!resp.ok && resp.status !== 204) throw new Error("HTTP " + resp.status);
        recordFrameSent(w, h, blob.size, "HTTP");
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
