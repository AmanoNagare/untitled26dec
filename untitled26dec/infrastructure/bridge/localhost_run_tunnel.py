"""OS 標準 ssh で localhost.run の無料 HTTPS トンネルを張るラッパー。"""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

from untitled26dec.infrastructure.bridge.bridge_log import emit_log
from untitled26dec.infrastructure.bridge.tunnel_discovery import extract_localhost_run_url


class LocalhostRunTunnel:
    """OS 標準の ssh コマンドで localhost.run (ワイルドカード DNS *.lhr.life) の無料 HTTPS トンネルを張るラッパー。"""

    def __init__(self, ssh_binary: Path, verbose_logs: bool = True) -> None:
        self._ssh_binary = ssh_binary
        self._verbose_logs = verbose_logs
        self._proc: subprocess.Popen[str] | None = None
        self._reader_thread: threading.Thread | None = None
        self._url_ready = threading.Event()
        self._public_url: str | None = None
        self._recent_lines: list[str] = []

    @property
    def public_url(self) -> str | None:
        return self._public_url

    def start(self, local_port: int, timeout: float = 15.0) -> str:
        """SSH リバーストンネルを起動し、発行された https://*.lhr.life URL を返す。"""
        null_file = "NUL" if sys.platform == "win32" else "/dev/null"
        cmd = [
            str(self._ssh_binary), "-o", "StrictHostKeyChecking=no", "-o", f"UserKnownHostsFile={null_file}",
            "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
            "-T", "-R", f"80:127.0.0.1:{local_port}", "nokey@localhost.run", "--", "--output", "json",
        ]
        self._url_ready.clear()
        self._public_url = None
        self._recent_lines.clear()
        self._proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1)
        self._reader_thread = threading.Thread(target=self._consume_output, daemon=True)
        self._reader_thread.start()

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._url_ready.wait(timeout=0.2):
                assert self._public_url is not None
                if self._verbose_logs: emit_log("TUNNEL", f"localhost.run ready (wildcard DNS, instant resolution): {self._public_url}")
                return self._public_url
            if self._proc.poll() is not None: break

        self.stop()
        tail = "\n".join(self._recent_lines[-8:])
        detail = f"ssh output:\n{tail}" if tail else "Outbound TCP port 22 may be blocked on this network."
        raise RuntimeError(f"Failed to start localhost.run SSH tunnel.\n{detail}")

    def _consume_output(self) -> None:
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
                    url = extract_localhost_run_url(stripped)
                    if url:
                        self._public_url = url
                        self._url_ready.set()
        except OSError:
            return

    def stop(self) -> None:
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
