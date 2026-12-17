"""物理 Web カメラまたはネットワークカメラブリッジを開くファクトリ関数。"""

from __future__ import annotations

import sys

import cv2

from untitled26dec.infrastructure.camera_sources.camera_stream import CameraStream
from untitled26dec.infrastructure.camera_sources.frame_source import FrameSource
from untitled26dec.infrastructure.camera_sources.network_camera_stream import NetworkCameraStream


def open_camera(source: int | str, width: int, height: int) -> FrameSource | None:
    """デバイス番号（物理 Web カメラ）または URL（ネットワークカメラ）から映像ソースを開く。"""
    if isinstance(source, str):
        stripped = source.strip()
        if stripped.startswith(("http://", "https://")): return NetworkCameraStream.connect(stripped, width, height)
        try:
            device_index = int(stripped)
        except ValueError:
            return None
    else: device_index = int(source)

    backends = [cv2.CAP_DSHOW, cv2.CAP_ANY] if sys.platform == "win32" else [cv2.CAP_ANY]
    for backend in backends:
        cap = cv2.VideoCapture(device_index, backend)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            ok, frame = cap.read()
            if ok and frame is not None and frame.size > 0: return CameraStream(cap, frame)
        cap.release()
    return None
