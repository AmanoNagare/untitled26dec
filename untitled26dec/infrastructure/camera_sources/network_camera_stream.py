"""camera_bridge.py から HTTP/MJPEG 経由で低遅延 JPEG フレームを受信するアダプター。"""

from __future__ import annotations

import http.client
import threading
import time
import urllib.parse

import numpy as np

from untitled26dec.infrastructure.camera_sources.frame_source import FrameSource
from untitled26dec.infrastructure.camera_sources.image_crop import _make_waiting_frame
from untitled26dec.infrastructure.camera_sources.mjpeg_client import (
    decode_jpeg, open_http_conn, probe_bridge, read_mjpeg_part_length, safe_close_conn,
)


class NetworkCameraStream(FrameSource):
    """camera_bridge.py から HTTP/MJPEG 経由で低遅延 JPEG フレームを受信するアダプター。"""

    def __init__(self, server_url: str, initial_frame: np.ndarray | None = None, timeout: float = 3.0) -> None:
        parsed = urllib.parse.urlparse(server_url.rstrip("/"))
        if parsed.scheme not in ("http", "https") or not parsed.hostname: raise ValueError(f"Invalid network camera URL: {server_url}")

        self._scheme = parsed.scheme
        self._host = parsed.hostname
        self._port = parsed.port or (443 if self._scheme == "https" else 80)
        self._base_path = parsed.path.rstrip("/")
        self._timeout = timeout

        self._lock = threading.Lock()
        self._frame: np.ndarray = initial_frame if initial_frame is not None else _make_waiting_frame()
        self._seq: int = 1 if initial_frame is not None else 0
        self._has_real_frame: bool = initial_frame is not None
        self._alive: bool = True
        self._stopped = threading.Event()
        self._active_conn: http.client.HTTPConnection | None = None

        self._thread = threading.Thread(target=self._receiver_loop, daemon=True)
        self._thread.start()

    @classmethod
    def connect(cls, server_url: str, width: int = 640, height: int = 360, timeout: float = 2.5) -> NetworkCameraStream | None:
        """中継サーバーへの到達性を確認し、接続可能であれば受信ストリームを開始する。"""
        del width, height
        parsed = urllib.parse.urlparse(server_url.rstrip("/"))
        if parsed.scheme not in ("http", "https") or not parsed.hostname: return None
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        reachable, initial_frame = probe_bridge(parsed.scheme, parsed.hostname, port, parsed.path.rstrip("/"), timeout)
        if not reachable: return None
        return cls(server_url, initial_frame, timeout)

    @staticmethod
    def _decode_jpeg(jpeg_bytes: bytes) -> np.ndarray | None:
        """JPEG バイト列を OpenCV の BGR 画像配列へデコードする。"""
        return decode_jpeg(jpeg_bytes)

    def _store_frame(self, img: np.ndarray) -> None:
        """デコード済みフレームを最新スロットへスレッドセーフに格納する。"""
        with self._lock:
            self._frame = img
            self._has_real_frame = True
            self._seq += 1

    def _receiver_loop(self) -> None:
        """MJPEG 受信を優先し、切断時は単発ポーリングへフォールバックしながら継続受信する。"""
        use_poll_only = self._base_path.endswith(("/frame", "/frame.jpg"))
        while not self._stopped.is_set():
            if use_poll_only:
                self._poll_single_frame()
                continue
            mjpeg_ok = self._consume_mjpeg_stream()
            if self._stopped.is_set(): break
            if not mjpeg_ok: self._poll_single_frame()

    def _consume_mjpeg_stream(self) -> bool:
        """/stream.mjpg に接続し、届く JPEG フレームを逐次デコードして格納する。"""
        stream_path = self._base_path if self._base_path.endswith("/stream.mjpg") else f"{self._base_path}/stream.mjpg"
        conn: http.client.HTTPConnection | None = None
        try:
            conn = open_http_conn(self._scheme, self._host, self._port, self._timeout)
            self._active_conn = conn
            conn.request("GET", stream_path)
            resp = conn.getresponse()
            if resp.status != 200:
                resp.read()
                return False

            while not self._stopped.is_set():
                line = resp.readline()
                if not line: break
                if not line.startswith(b"--"): continue
                length = read_mjpeg_part_length(resp, self._stopped)
                if length <= 0: continue
                jpeg_bytes = resp.read(length)
                if len(jpeg_bytes) == length:
                    img = decode_jpeg(jpeg_bytes)
                    if img is not None: self._store_frame(img)
            return True
        except (OSError, http.client.HTTPException, ValueError):
            if not self._stopped.is_set(): time.sleep(0.15)
            return False
        finally:
            self._active_conn = None
            safe_close_conn(conn)

    def _poll_single_frame(self) -> None:
        """/frame に対して単発 GET リクエストを送り、最新 JPEG フレームを取得する。"""
        frame_path = self._base_path if self._base_path.endswith(("/frame", "/frame.jpg")) else f"{self._base_path}/frame"
        conn: http.client.HTTPConnection | None = None
        try:
            conn = open_http_conn(self._scheme, self._host, self._port, self._timeout)
            self._active_conn = conn
            conn.request("GET", frame_path)
            resp = conn.getresponse()
            body = resp.read()
            if resp.status == 200 and body:
                img = decode_jpeg(body)
                if img is not None: self._store_frame(img)
        except (OSError, http.client.HTTPException, ValueError):
            pass
        finally:
            self._active_conn = None
            safe_close_conn(conn)
        if not self._stopped.is_set(): time.sleep(0.025)

    def get_latest(self) -> tuple[bool, np.ndarray, int]:
        """最新受信フレームとシーケンス番号を返す。"""
        with self._lock: return self._alive, self._frame, self._seq

    @property
    def has_real_frame(self) -> bool:
        """待機画面ではなく実映像フレームを1枚以上受信済みであれば True を返す。"""
        with self._lock: return self._has_real_frame

    def close(self) -> None:
        """受信スレッドとアクティブな HTTP コネクションを安全に終了する。"""
        self._stopped.set()
        safe_close_conn(self._active_conn)
        if self._thread.is_alive(): self._thread.join(timeout=1.5)
