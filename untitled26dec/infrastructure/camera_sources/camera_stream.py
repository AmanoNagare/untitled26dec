"""物理 Web カメラを別スレッドで継続読込する FrameSource アダプター。"""

from __future__ import annotations

import threading

import cv2
import numpy as np

from untitled26dec.infrastructure.camera_sources.frame_source import FrameSource


class CameraStream(FrameSource):
    """物理 Web カメラを別スレッドで継続読込し、常に最新フレームを返すアダプター。"""

    def __init__(self, cap: cv2.VideoCapture, initial_frame: np.ndarray) -> None:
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
                with self._lock: self._alive = False
                break
            with self._lock:
                self._frame = frame
                self._seq += 1

    def get_latest(self) -> tuple[bool, np.ndarray, int]:
        """最新のカメラフレームとシーケンス番号をスレッドセーフに取得する。"""
        with self._lock: return self._alive, self._frame, self._seq

    def close(self) -> None:
        """読込スレッドを終了し、OpenCV の VideoCapture を解放する。"""
        self._stopped.set()
        if self._thread.is_alive(): self._thread.join(timeout=1.0)
        self._cap.release()
