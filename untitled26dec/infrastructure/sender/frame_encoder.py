"""テストパターン生成・JPEG エンコード・ローカル Web カメラ取得ヘルパー。"""

from __future__ import annotations

import math
import sys

import cv2
import numpy as np


def generate_dummy_frame(frame_idx: int, width: int = 640, height: int = 360) -> np.ndarray:
    """物理カメラがない環境で通信テストするためのアニメーション BGR テスト画像を生成する。"""
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :] = (24, 18, 14)

    for x in range(0, width, 64): cv2.line(frame, (x, 0), (x, height), (48, 38, 30), 1)
    for y in range(0, height, 60): cv2.line(frame, (0, y), (width, y), (48, 38, 30), 1)

    phase = frame_idx * 0.08
    lx, ly = int(width * (0.30 + 0.08 * math.sin(phase))), int(height * (0.50 + 0.10 * math.cos(phase * 0.8)))
    rx, ry = int(width * (0.70 - 0.08 * math.sin(phase))), int(height * (0.50 - 0.10 * math.cos(phase * 0.8)))

    cv2.circle(frame, (lx, ly), 22, (255, 235, 60), 3, cv2.LINE_AA)
    cv2.circle(frame, (rx, ry), 22, (215, 75, 255), 3, cv2.LINE_AA)
    label = f"Untitled26Dec DUMMY STREAM  #{frame_idx:05d}"
    cv2.putText(frame, label, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (235, 240, 250), 2, cv2.LINE_AA)
    return frame


def encode_frame_jpeg(frame: np.ndarray, max_width: int, quality: int) -> bytes:
    """BGR 画像を最大幅 max_width 以下に縮小し、指定品質の JPEG バイト列へ圧縮する。"""
    fh, fw = frame.shape[:2]
    if fw > max_width > 0:
        new_h = max(1, int(round(fh * (max_width / fw))))
        resized = cv2.resize(frame, (max_width, new_h), interpolation=cv2.INTER_LINEAR)
    else: resized = frame

    params = [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)]
    ok, buf = cv2.imencode(".jpg", resized, params)
    if not ok: raise RuntimeError("Failed to JPEG-encode frame.")
    return buf.tobytes()


def open_local_camera(device_index: int, width: int) -> cv2.VideoCapture | None:
    """ローカル Web カメラを開き、初回フレーム読込まで確認して返す。"""
    backends = [cv2.CAP_DSHOW, cv2.CAP_ANY] if sys.platform == "win32" else [cv2.CAP_ANY]
    target_h = int(round(width * 9 / 16))
    for backend in backends:
        cap = cv2.VideoCapture(device_index, backend)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, target_h)
            ok, frame = cap.read()
            if ok and frame is not None and frame.size > 0: return cap
        cap.release()
    return None
