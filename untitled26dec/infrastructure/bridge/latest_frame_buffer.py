"""最新 JPEG フレーム1枚のみを保持するスレッドセーフバッファ。"""

from __future__ import annotations

import threading
import time


class LatestFrameBuffer:
    """最新 JPEG フレーム1枚のみを保持するスレッドセーフなバッファ（遅延滞留・逆順反映ゼロ）。"""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._jpeg: bytes | None = None
        self._seq: int = 0
        self._updated_at: float = 0.0
        self._last_client_session: str = ""
        self._last_client_seq: int = 0

    def update(self, jpeg_bytes: bytes, *, client_session: str = "", client_seq: int | None = None) -> int:
        """最新フレームを上書き保存し、待機中クライアントへ即時通知する。"""
        with self._cond:
            if client_seq is not None:
                if client_session == self._last_client_session and client_seq <= self._last_client_seq: return self._seq
                self._last_client_session = client_session
                self._last_client_seq = client_seq
            self._jpeg = jpeg_bytes
            self._seq += 1
            self._updated_at = time.time()
            self._cond.notify_all()
            return self._seq

    def get_latest(self) -> tuple[bytes | None, int, float]:
        """最新の (JPEG バイト列, シーケンス番号, 更新時刻) を返す。"""
        with self._cond: return self._jpeg, self._seq, self._updated_at

    def wait_for_next(self, last_seq: int, timeout: float = 1.0) -> tuple[bytes | None, int]:
        """指定シーケンス番号より新しいフレームが届くまで最大 timeout 秒待機する。"""
        with self._cond:
            if self._seq == last_seq: self._cond.wait(timeout=timeout)
            return self._jpeg, self._seq
