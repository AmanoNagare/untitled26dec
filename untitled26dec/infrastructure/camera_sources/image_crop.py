"""カメラフレームのアスペクト比維持クロップおよび待機フレーム生成ユーティリティ。"""

from __future__ import annotations

import numpy as np


def center_crop_cover(frame: np.ndarray, target_aspect: float) -> np.ndarray:
    """引き伸ばし歪みを防ぐため、目標アスペクト比に合わせて中央クロップする。"""
    fh, fw = frame.shape[:2]
    if fh <= 0 or fw <= 0 or target_aspect <= 0.0: return frame

    src_aspect = fw / fh
    if abs(src_aspect - target_aspect) < 1e-4: return frame

    if src_aspect > target_aspect:
        crop_w = max(1, min(fw, int(round(fh * target_aspect))))
        x0 = (fw - crop_w) // 2
        return frame[:, x0 : x0 + crop_w]

    crop_h = max(1, min(fh, int(round(fw / target_aspect))))
    y0 = (fh - crop_h) // 2
    return frame[y0 : y0 + crop_h, :]


def _make_waiting_frame(width: int = 640, height: int = 360) -> np.ndarray:
    """送信側カメラ接続前に表示するダーク背景の待機フレームを生成する。"""
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :] = (20, 13, 10)
    return frame
