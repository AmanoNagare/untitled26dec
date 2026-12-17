"""受信フレームの初回到着・定期 FPS サマリーログを出力する統計トラッカー。"""

from __future__ import annotations

import threading
import time

from untitled26dec.infrastructure.bridge.bridge_log import emit_log


class StreamStatsTracker:
    """受信フレームの初回到着・定期 FPS ログをまとめて出力するための状態管理。"""

    def __init__(self, log_interval_sec: float = 5.0, enabled: bool = True) -> None:
        self._lock = threading.Lock()
        self._log_interval_sec = log_interval_sec
        self._enabled = enabled
        self._total_frames = 0
        self._window_frames = 0
        self._window_start = 0.0
        self._last_sender = ""

    def record_frame(self, sender_label: str, byte_len: int) -> None:
        """フレーム受信を記録し、初回および一定間隔ごとにサマリーログを出力する。"""
        now = time.monotonic()
        msg: str | None = None
        with self._lock:
            self._total_frames += 1
            self._window_frames += 1
            kb = byte_len / 1024.0
            if self._total_frames == 1 or sender_label != self._last_sender:
                self._last_sender = sender_label
                self._window_start = now
                self._window_frames = 0
                msg = f"First frame received from {sender_label} ({kb:.1f} KB, seq={self._total_frames})"
            else:
                elapsed = now - self._window_start
                if elapsed >= self._log_interval_sec:
                    fps = self._window_frames / max(elapsed, 1e-3)
                    msg = f"Receiving {fps:.1f} FPS from {sender_label} (total={self._total_frames}, last={kb:.1f} KB)"
                    self._window_start = now
                    self._window_frames = 0
        if msg and self._enabled: emit_log("STREAM", msg)
