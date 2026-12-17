"""MediaPipe による軽量ハンドトラッキング（左右人差し指検出・EMA 平滑化・デバッグ情報収集）。"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Literal

import mediapipe as mp
import numpy as np

from untitled26dec.domain.constants import HandSide
from untitled26dec.domain.math_utils import clamp
from untitled26dec.domain.models.finger_state import FingerState
from untitled26dec.domain.models.hand_debug_info import HandDebugInfo
from untitled26dec.infrastructure.camera_sources import (
    CameraStream, FrameSource, NetworkCameraStream, center_crop_cover, open_camera,
)
from untitled26dec.infrastructure.tracking.landmark_detector import (
    RawCandidate, assign_candidates, detect_solutions, detect_tasks, prepare_inference_rgb,
)
from untitled26dec.infrastructure.tracking.model_downloader import (
    DEFAULT_MODEL_PATH, MODEL_URL, ensure_hand_landmarker_model,
)


class HandTracker:
    """幅 640px 以下に軽量化したフレームから左右の人差し指先座標を追跡するクラス。"""

    INFER_MAX_WIDTH = 640

    def __init__(self, smoothing: float = 0.58, model_path: Path = DEFAULT_MODEL_PATH) -> None:
        self._smoothing = smoothing
        self._prev: dict[HandSide, tuple[float, float]] = {}
        self._backend: Literal["tasks", "solutions"]
        self._landmarker: Any = None
        self._hands: Any = None
        self._last_ts_ms = 0
        self.last_debug_hands: list[HandDebugInfo] = []
        self.last_infer_ms: float = 0.0
        self.last_infer_size: tuple[int, int] = (0, 0)

        if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands"):
            self._backend = "solutions"
            self._hands = mp.solutions.hands.Hands(static_image_mode=False, max_num_hands=2, model_complexity=0, min_detection_confidence=0.45, min_tracking_confidence=0.45)
        else:
            self._backend = "tasks"
            resolved_model = ensure_hand_landmarker_model(model_path)
            vision = mp.tasks.vision
            base_opts = mp.tasks.BaseOptions(model_asset_path=str(resolved_model))
            options = vision.HandLandmarkerOptions(base_options=base_opts, running_mode=vision.RunningMode.VIDEO, num_hands=2, min_hand_detection_confidence=0.45, min_hand_presence_confidence=0.45, min_tracking_confidence=0.45)
            self._landmarker = vision.HandLandmarker.create_from_options(options)

    def _prepare_inference_rgb(self, mirrored_bgr: np.ndarray) -> np.ndarray:
        """アスペクト比を維持したまま推論用 RGB 画像を幅 640px 以下へ縮小する。"""
        return prepare_inference_rgb(mirrored_bgr, self.INFER_MAX_WIDTH)

    def _smooth_fingers(self, assigned: dict[HandSide, RawCandidate]) -> tuple[dict[HandSide, FingerState], list[HandDebugInfo]]:
        """EMA 平滑化を適用して左右 FingerState とデバッグ用詳細一覧を構築する。"""
        output: dict[HandSide, FingerState] = {}
        debug_hands: list[HandDebugInfo] = []
        for side in ("left", "right"):
            if side in assigned:
                _, raw_x, raw_y, active, raw_label, pts = assigned[side]
                rx, ry = clamp(raw_x, 0.0, 1.0), clamp(raw_y, 0.0, 1.0)
                if side in self._prev:
                    px, py = self._prev[side]
                    sx, sy = px + self._smoothing * (rx - px), py + self._smoothing * (ry - py)
                else: sx, sy = rx, ry
                self._prev[side] = (sx, sy)
                output[side] = FingerState(sx, sy, active, True)
                debug_hands.append(HandDebugInfo(side, raw_label, pts, active, (rx, ry), (sx, sy)))
            else:
                self._prev.pop(side, None)
                output[side] = FingerState(0.0, 0.0, False, False)
        return output, debug_hands

    def process(self, mirrored_bgr: np.ndarray, timestamp_ms: int) -> dict[HandSide, FingerState]:
        """鏡像 BGR 画像から左右の FingerState を推論・平滑化し、デバッグ情報も更新する。"""
        t0 = time.perf_counter()
        rgb = self._prepare_inference_rgb(mirrored_bgr)
        h, w = rgb.shape[:2]
        if self._backend == "solutions": candidates = detect_solutions(self._hands, rgb)
        else:
            if timestamp_ms <= self._last_ts_ms: timestamp_ms = self._last_ts_ms + 1
            self._last_ts_ms = timestamp_ms
            candidates = detect_tasks(self._landmarker, rgb, timestamp_ms)
        output, debug_hands = self._smooth_fingers(assign_candidates(candidates))
        self.last_debug_hands = debug_hands
        self.last_infer_ms = (time.perf_counter() - t0) * 1000.0
        self.last_infer_size = (w, h)
        return output

    def get_debug_snapshot(self) -> dict[str, Any]:
        """F3 デバッグオーバーレイ描画用に直近の MediaPipe 認識スナップショットを返す。"""
        return {
            "backend": getattr(self, "_backend", "unknown"),
            "infer_size": getattr(self, "last_infer_size", (0, 0)),
            "infer_ms": getattr(self, "last_infer_ms", 0.0),
            "hands": list(getattr(self, "last_debug_hands", [])),
        }

    def close(self) -> None:
        """MediaPipe 推論リソースを安全に解放する。"""
        if self._hands is not None:
            self._hands.close()
            self._hands = None
        if self._landmarker is not None:
            self._landmarker.close()
            self._landmarker = None


__all__ = [
    "DEFAULT_MODEL_PATH", "MODEL_URL", "FrameSource", "CameraStream", "NetworkCameraStream",
    "center_crop_cover", "open_camera", "ensure_hand_landmarker_model", "HandTracker",
]
