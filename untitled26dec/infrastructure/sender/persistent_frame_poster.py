"""Keep-Alive 接続と自動再接続で /frame へ JPEG を連続 POST するクライアント。"""

from __future__ import annotations

import http.client
import ssl
import urllib.parse


class PersistentFramePoster:
    """Keep-Alive 接続と自動再接続を使って /frame へ JPEG を連続 POST するクライアント。"""

    def __init__(self, server_url: str, timeout: float = 3.0) -> None:
        parsed = urllib.parse.urlparse(server_url.rstrip("/"))
        if parsed.scheme not in ("http", "https") or not parsed.hostname: raise ValueError(f"Invalid server URL: {server_url}")
        self._scheme = parsed.scheme
        self._host = parsed.hostname
        self._port = parsed.port or (443 if self._scheme == "https" else 80)
        base_path = parsed.path.rstrip("/")
        self._endpoint = base_path if base_path.endswith("/frame") else f"{base_path}/frame"
        self._timeout = timeout
        self._conn: http.client.HTTPConnection | None = None

    def _connect(self) -> http.client.HTTPConnection:
        """HTTP または HTTPS 接続を確立する。"""
        if self._scheme == "https":
            ctx = ssl._create_unverified_context()
            return http.client.HTTPSConnection(self._host, self._port, timeout=self._timeout, context=ctx)
        return http.client.HTTPConnection(self._host, self._port, timeout=self._timeout)

    def post_jpeg(self, jpeg_bytes: bytes) -> bool:
        """JPEG バイト列を POST 送信する（切断時は最大1回再接続してリトライ）。"""
        headers = {"Content-Type": "image/jpeg", "Content-Length": str(len(jpeg_bytes)), "Connection": "keep-alive"}
        for _ in range(2):
            try:
                if self._conn is None: self._conn = self._connect()
                self._conn.request("POST", self._endpoint, body=jpeg_bytes, headers=headers)
                resp = self._conn.getresponse()
                resp.read()
                return 200 <= resp.status < 300
            except OSError:
                self.close()
        return False

    def close(self) -> None:
        """現在の HTTP 接続を安全に閉じる。"""
        if self._conn is None: return
        try:
            self._conn.close()
        except Exception:
            pass
        self._conn = None
