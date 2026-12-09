"""物理 Web カメラおよびネットワークカメラ中継サーバーからの非同期フレーム取得層。"""

from __future__ import annotations

import http.client
import ssl
import sys
import threading
import time
import urllib.parse
from abc import ABC, abstractmethod

import cv2
import numpy as np


def center_crop_cover(frame: np.ndarray, target_aspect: float) -> np.ndarray:
    """引き伸ばし歪みを防ぐため、目標アスペクト比に合わせて中央クロップする。

    Args:
        frame: 入力 BGR 画像配列。
        target_aspect: 表示ウィンドウの目標アスペクト比（幅 / 高さ）。
    """
    fh, fw = frame.shape[:2]
    if fh <= 0 or fw <= 0 or target_aspect <= 0.0:
        return frame

    src_aspect = fw / fh
    if abs(src_aspect - target_aspect) < 1e-4:
        return frame

    if src_aspect > target_aspect:
        crop_w = max(1, min(fw, int(round(fh * target_aspect))))
        x0 = (fw - crop_w) // 2
        return frame[:, x0 : x0 + crop_w]

    crop_h = max(1, min(fh, int(round(fw / target_aspect))))
    y0 = (fh - crop_h) // 2
    return frame[y0 : y0 + crop_h, :]


class FrameSource(ABC):
    """取得元に依存せず最新 BGR フレームを提供する抽象アダプターインターフェース。"""

    @abstractmethod
    def get_latest(self) -> tuple[bool, np.ndarray, int]:
        """(接続生存フラグ, BGR画像, 単調増加シーケンス番号) を返す。"""

    @abstractmethod
    def close(self) -> None:
        """バックグラウンド取得スレッドを停止し、関連リソースを解放する。"""


class CameraStream(FrameSource):
    """物理 Web カメラを別スレッドで継続読込し、常に最新フレームを返すアダプター。"""

    def __init__(self, cap: cv2.VideoCapture, initial_frame: np.ndarray) -> None:
        """物理カメラ取得スレッドを初期化・開始する。

        Args:
            cap: オープン済みの OpenCV VideoCapture オブジェクト。
            initial_frame: 接続確認時に取得済みの初回 BGR フレーム。
        """
        self._cap = cap
        self._lock = threading.Lock()
        self._frame: np.ndarray = initial_frame
        self._seq: int = 1
        self._alive: bool = True
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._reader_loop, daemon=True)
        self._thread.start()

    def _reader_loop(self) -> None:
        """カメラから最新フレームを継続取得して内部バッファを上書きする。"""
        while not self._stopped.is_set():
            ok, frame = self._cap.read()
            if not ok or frame is None or frame.size == 0:
                with self._lock:
                    self._alive = False
                break
            with self._lock:
                self._frame = frame
                self._seq += 1

    def get_latest(self) -> tuple[bool, np.ndarray, int]:
        """最新のカメラフレームとシーケンス番号をスレッドセーフに取得する。"""
        with self._lock:
            return self._alive, self._frame, self._seq

    def close(self) -> None:
        """読込スレッドを終了し、OpenCV の VideoCapture を解放する。"""
        self._stopped.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._cap.release()


def _make_waiting_frame(width: int = 640, height: int = 360) -> np.ndarray:
    """送信側カメラ接続前に表示するダーク背景の待機フレームを生成する。"""
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :] = (20, 13, 10)
    return frame


class NetworkCameraStream(FrameSource):
    """camera_bridge.py から HTTP/MJPEG 経由で低遅延 JPEG フレームを受信するアダプター。"""

    def __init__(
        self,
        server_url: str,
        initial_frame: np.ndarray | None = None,
        timeout: float = 3.0,
    ) -> None:
        """ネットワークカメラ受信スレッドを初期化・開始する。

        Args:
            server_url: camera_bridge.py のベース URL（例: "http://localhost:8765"）。
            initial_frame: 疎通確認時に取得できた初期 BGR フレーム（未取得時は None）。
            timeout: HTTP 接続・読込のタイムアウト秒数。
        """
        parsed = urllib.parse.urlparse(server_url.rstrip("/"))
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError(f"Invalid network camera URL: {server_url}")

        self._scheme = parsed.scheme
        self._host = parsed.hostname
        self._port = parsed.port or (443 if self._scheme == "https" else 80)
        self._base_path = parsed.path.rstrip("/")
        self._timeout = timeout

        self._lock = threading.Lock()
        self._frame: np.ndarray = (
            initial_frame if initial_frame is not None else _make_waiting_frame()
        )
        self._seq: int = 1 if initial_frame is not None else 0
        self._has_real_frame: bool = initial_frame is not None
        self._alive: bool = True
        self._stopped = threading.Event()
        self._active_conn: http.client.HTTPConnection | None = None

        self._thread = threading.Thread(target=self._receiver_loop, daemon=True)
        self._thread.start()

    @classmethod
    def connect(
        cls, server_url: str, width: int = 640, height: int = 360, timeout: float = 2.5
    ) -> NetworkCameraStream | None:
        """中継サーバーへの到達性を確認し、接続可能であれば受信ストリームを開始する。

        Args:
            server_url: 接続先カメラブリッジサーバーの URL。
            width: 呼び出し側インターフェース互換のための希望幅（未使用）。
            height: 呼び出し側インターフェース互換のための希望高さ（未使用）。
            timeout: 初回疎通確認およびストリーム読込のタイムアウト秒数。
        """
        del width, height
        parsed = urllib.parse.urlparse(server_url.rstrip("/"))
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return None

        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        reachable, initial_frame = cls._probe_bridge(
            parsed.scheme, parsed.hostname, port, parsed.path.rstrip("/"), timeout
        )
        if not reachable:
            return None
        return cls(server_url=server_url, initial_frame=initial_frame, timeout=timeout)

    @classmethod
    def _probe_bridge(
        cls, scheme: str, host: str, port: int, base_path: str, timeout: float
    ) -> tuple[bool, np.ndarray | None]:
        """/frame および /health へ疎通確認を行い、受信済み初期フレームがあれば取得する。"""
        probe_path = base_path if base_path.endswith(("/frame", "/frame.jpg")) else f"{base_path}/frame"
        health_path = (
            f"{base_path}/health"
            if not base_path.endswith(("/frame", "/frame.jpg", "/stream.mjpg"))
            else ""
        )
        conn: http.client.HTTPConnection | None = None
        try:
            conn = cls._open_conn(scheme, host, port, timeout)
            conn.request("GET", probe_path)
            resp = conn.getresponse()
            body = resp.read()
            if resp.status == 200 and body:
                return True, cls._decode_jpeg(body)
            if resp.status == 204:
                return True, None
            if health_path:
                conn.close()
                conn = cls._open_conn(scheme, host, port, timeout)
                conn.request("GET", health_path)
                resp2 = conn.getresponse()
                resp2.read()
                return (200 <= resp2.status < 300), None
            return False, None
        except OSError:
            return False, None
        finally:
            cls._safe_close(conn)

    @staticmethod
    def _open_conn(
        scheme: str, host: str, port: int, timeout: float
    ) -> http.client.HTTPConnection:
        """HTTP または自己署名証明書対応 HTTPS コネクションを生成する。"""
        if scheme == "https":
            ctx = ssl._create_unverified_context()
            return http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
        return http.client.HTTPConnection(host, port, timeout=timeout)

    @staticmethod
    def _safe_close(conn: http.client.HTTPConnection | None) -> None:
        """例外を握りつぶしつつ HTTP コネクションを安全に閉じる。"""
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    @staticmethod
    def _decode_jpeg(jpeg_bytes: bytes) -> np.ndarray | None:
        """JPEG バイト列を OpenCV の BGR 画像配列へデコードする。"""
        arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
        if arr.size == 0:
            return None
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        return img if (img is not None and img.size > 0) else None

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
            if not use_poll_only:
                mjpeg_ok = self._consume_mjpeg_stream()
                if self._stopped.is_set():
                    break
                if not mjpeg_ok:
                    self._poll_single_frame()
            else:
                self._poll_single_frame()

    def _read_mjpeg_part_length(self, resp: http.client.HTTPResponse) -> int:
        """MJPEG 各パートのヘッダから Content-Length を読み取る。"""
        content_length = 0
        while not self._stopped.is_set():
            hdr = resp.readline()
            if not hdr or hdr in (b"\r\n", b"\n"):
                break
            if hdr.lower().startswith(b"content-length:"):
                try:
                    content_length = int(hdr.split(b":", 1)[1].strip())
                except ValueError:
                    content_length = 0
        return content_length

    def _consume_mjpeg_stream(self) -> bool:
        """/stream.mjpg に接続し、届く JPEG フレームを逐次デコードして格納する。"""
        stream_path = (
            self._base_path if self._base_path.endswith("/stream.mjpg") else f"{self._base_path}/stream.mjpg"
        )
        conn: http.client.HTTPConnection | None = None
        try:
            conn = self._open_conn(self._scheme, self._host, self._port, self._timeout)
            self._active_conn = conn
            conn.request("GET", stream_path)
            resp = conn.getresponse()
            if resp.status != 200:
                resp.read()
                return False

            while not self._stopped.is_set():
                line = resp.readline()
                if not line:
                    break
                if not line.startswith(b"--"):
                    continue
                length = self._read_mjpeg_part_length(resp)
                if length > 0:
                    jpeg_bytes = resp.read(length)
                    if len(jpeg_bytes) == length:
                        img = self._decode_jpeg(jpeg_bytes)
                        if img is not None:
                            self._store_frame(img)
            return True
        except (OSError, http.client.HTTPException, ValueError):
            if not self._stopped.is_set():
                time.sleep(0.15)
            return False
        finally:
            self._active_conn = None
            self._safe_close(conn)

    def _poll_single_frame(self) -> None:
        """/frame に対して単発 GET リクエストを送り、最新 JPEG フレームを取得する。"""
        frame_path = (
            self._base_path
            if self._base_path.endswith(("/frame", "/frame.jpg"))
            else f"{self._base_path}/frame"
        )
        conn: http.client.HTTPConnection | None = None
        try:
            conn = self._open_conn(self._scheme, self._host, self._port, self._timeout)
            self._active_conn = conn
            conn.request("GET", frame_path)
            resp = conn.getresponse()
            body = resp.read()
            if resp.status == 200 and body:
                img = self._decode_jpeg(body)
                if img is not None:
                    self._store_frame(img)
        except (OSError, http.client.HTTPException, ValueError):
            pass
        finally:
            self._active_conn = None
            self._safe_close(conn)
        if not self._stopped.is_set():
            time.sleep(0.025)

    def get_latest(self) -> tuple[bool, np.ndarray, int]:
        """最新受信フレームとシーケンス番号を返す。"""
        with self._lock:
            return self._alive, self._frame, self._seq

    @property
    def has_real_frame(self) -> bool:
        """待機画面ではなく実映像フレームを1枚以上受信済みであれば True を返す。"""
        with self._lock:
            return self._has_real_frame

    def close(self) -> None:
        """受信スレッドとアクティブな HTTP コネクションを安全に終了する。"""
        self._stopped.set()
        self._safe_close(self._active_conn)
        if self._thread.is_alive():
            self._thread.join(timeout=1.5)


def open_camera(source: int | str, width: int, height: int) -> FrameSource | None:
    """デバイス番号（物理 Web カメラ）または URL（ネットワークカメラ）から映像ソースを開く。

    Args:
        source: 物理カメラのデバイス番号（0 等）またはブリッジ URL（http://...）。
        width: 物理カメラ取得時に要求するフレーム幅（ピクセル）。
        height: 物理カメラ取得時に要求するフレーム高さ（ピクセル）。
    """
    if isinstance(source, str):
        stripped = source.strip()
        if stripped.startswith(("http://", "https://")):
            return NetworkCameraStream.connect(stripped, width=width, height=height)
        try:
            device_index = int(stripped)
        except ValueError:
            return None
    else:
        device_index = int(source)

    backends = [cv2.CAP_DSHOW, cv2.CAP_ANY] if sys.platform == "win32" else [cv2.CAP_ANY]
    for backend in backends:
        cap = cv2.VideoCapture(device_index, backend)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            ok, frame = cap.read()
            if ok and frame is not None and frame.size > 0:
                return CameraStream(cap, frame)
        cap.release()
    return None
