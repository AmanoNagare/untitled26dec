"""cloudflared Quick Tunnel 子プロセスを起動・監視・終了するラッパー。"""

from __future__ import annotations

import json
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from untitled26dec.infrastructure.bridge.bridge_log import emit_log
from untitled26dec.infrastructure.bridge.tunnel_discovery import extract_trycloudflare_url

_LOG_KEYWORDS = ("registered tunnel connection", "err ", "error", "failed", "unregistered tunnel connection")


class CloudflareQuickTunnel:
    """cloudflared Quick Tunnel 子プロセスを起動・監視・終了するラッパー。"""

    def __init__(self, binary_path: Path, verbose_logs: bool = True) -> None:
        self._binary_path = binary_path
        self._verbose_logs = verbose_logs
        self._proc: subprocess.Popen[str] | None = None
        self._reader_thread: threading.Thread | None = None
        self._url_ready = threading.Event()
        self._conn_registered = threading.Event()
        self._public_url: str | None = None
        self._recent_lines: list[str] = []

    @property
    def public_url(self) -> str | None:
        return self._public_url

    @staticmethod
    def _wait_for_dns_via_doh(hostname: str, timeout: float = 15.0) -> bool:
        """Cloudflare 1.1.1.1 DoH 経由で DNS 公開完了を確認する。"""
        url = f"https://1.1.1.1/dns-query?name={urllib.parse.quote(hostname, safe='')}&type=A"
        req = urllib.request.Request(url, headers={"Accept": "application/dns-json"})
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if data.get("Status") == 0 and data.get("Answer"): return True
            except Exception:
                pass
            time.sleep(0.75)
        return False

    def _wait_edge_and_dns(self) -> str:
        """エッジ登録と 1.1.1.1 DoH DNS 反映を待機して公開 URL を返す。"""
        assert self._public_url is not None
        if self._verbose_logs: emit_log("TUNNEL", "Waiting for edge registration & Cloudflare DNS propagation (via 1.1.1.1 DoH)...")
        self._conn_registered.wait(timeout=10.0)
        host = urllib.parse.urlsplit(self._public_url).hostname or ""
        if host:
            if self._wait_for_dns_via_doh(host, timeout=15.0):
                time.sleep(2.0)
                if self._verbose_logs: emit_log("TUNNEL", f"DNS published globally for {host} (safe to scan QR now)")
            elif self._verbose_logs: emit_log("TUNNEL", f"Could not verify DNS via 1.1.1.1 for {host}; wait ~5s before opening on phone.")
        return self._public_url

    def start(self, local_url: str, timeout: float = 25.0, max_attempts: int = 2) -> str:
        """Quick Tunnel を起動し、公開 HTTPS URL を返す。"""
        cmd = [str(self._binary_path), "tunnel", "--url", local_url, "--no-autoupdate"]
        last_tail = ""
        for attempt in range(1, max(1, max_attempts) + 1):
            self._url_ready.clear()
            self._conn_registered.clear()
            self._public_url = None
            self._recent_lines.clear()
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1)
            self._reader_thread = threading.Thread(target=self._consume_output, daemon=True)
            self._reader_thread.start()

            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if self._url_ready.wait(timeout=0.2): return self._wait_edge_and_dns()
                if self._proc.poll() is not None: break

            self.stop()
            last_tail = "\n".join(self._recent_lines[-8:])
            is_rate_limited = "429" in last_tail or "tunnelstore" in last_tail.lower()
            if attempt < max_attempts and is_rate_limited:
                wait_sec = 3.0 * attempt
                if self._verbose_logs: emit_log("TUNNEL", f"Quick Tunnel returned temporary 429 (attempt {attempt}/{max_attempts}); retrying in {wait_sec:.1f}s...")
                time.sleep(wait_sec)
                continue
            break

        detail = f"cloudflared output:\n{last_tail}" if last_tail else "Check network/proxy settings."
        raise RuntimeError(f"Failed to start Cloudflare Quick Tunnel within timeout.\n{detail}")

    def _consume_output(self) -> None:
        """cloudflared の出力を監視し、公開 URL の抽出と主要ログ出力を行う。"""
        assert self._proc is not None
        stream = self._proc.stdout
        if stream is None: return
        try:
            for line in stream:
                stripped = line.strip()
                if not stripped: continue
                self._recent_lines.append(stripped)
                if len(self._recent_lines) > 40: self._recent_lines.pop(0)
                if not self._url_ready.is_set():
                    url = extract_trycloudflare_url(stripped)
                    if url:
                        self._public_url = url
                        self._url_ready.set()
                lower = stripped.lower()
                if "registered tunnel connection" in lower: self._conn_registered.set()
                if self._verbose_logs and any(kw in lower for kw in _LOG_KEYWORDS): emit_log("TUNNEL", stripped)
        except OSError:
            return

    def stop(self) -> None:
        """起動中の cloudflared プロセスを安全に終了する。"""
        proc = self._proc
        if proc is None: return
        self._proc = None
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
