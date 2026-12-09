"""MediaPipe による軽量ハンドトラッキング（左右人差し指検出・EMA 平滑化・デバッグ情報収集）。"""

from __future__ import annotations

import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Literal

import cv2
import mediapipe as mp
import numpy as np

from untitled26dec.domain.models import FingerState, HandDebugInfo, HandSide, clamp
from untitled26dec.infrastructure.camera_sources import (
    CameraStream,
    FrameSource,
    NetworkCameraStream,
    center_crop_cover,
    open_camera,
)

DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "hand_landmarker.task"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"
)

# 推論直後の片手候補: (割当側, x, y, 有効フラグ, 元ラベル, 21ランドマーク座標列)
_RawCandidate = tuple[HandSide, float, float, bool, str, tuple[tuple[float, float], ...]]


def ensure_hand_landmarker_model(model_path: Path = DEFAULT_MODEL_PATH) -> Path:
    """MediaPipe HandLandmarker モデルが存在しなければ自動ダウンロードしてパスを返す。

    Args:
        model_path: モデルファイル (.task) の保存先パス。既存かつサイズ 0 超ならそのまま使用する。
    """
    if model_path.exists() and model_path.stat().st_size > 0:
        return model_path

    model_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading MediaPipe HandLandmarker model to {model_path} ...", file=sys.stderr)
    try:
        urllib.request.urlretrieve(MODEL_URL, model_path)
    except Exception as exc:
        if model_path.exists():
            model_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"Failed to download hand_landmarker.task from {MODEL_URL}: {exc}"
        ) from exc
    return model_path


class HandTracker:
    """幅 640px 以下に軽量化したフレームから左右の人差し指先座標を追跡するクラス。"""

    INFER_MAX_WIDTH = 640

    def __init__(self, smoothing: float = 0.58, model_path: Path = DEFAULT_MODEL_PATH) -> None:
        """ハンドトラッカーを初期化する。

        Args:
            smoothing: 指数移動平均 (EMA) の追従係数 (0.0〜1.0)。大きいほど応答が速く手ブレ補正は弱い。
            model_path: Tasks API 使用時に読み込む hand_landmarker.task モデルのパス。
        """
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
            self._hands = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=2,
                model_complexity=0,
                min_detection_confidence=0.45,
                min_tracking_confidence=0.45,
            )
        else:
            self._backend = "tasks"
            resolved_model = ensure_hand_landmarker_model(model_path)
            vision = mp.tasks.vision
            options = vision.HandLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(resolved_model)),
                running_mode=vision.RunningMode.VIDEO,
                num_hands=2,
                min_hand_detection_confidence=0.45,
                min_hand_presence_confidence=0.45,
                min_tracking_confidence=0.45,
            )
            self._landmarker = vision.HandLandmarker.create_from_options(options)

    def _prepare_inference_rgb(self, mirrored_bgr: np.ndarray) -> np.ndarray:
        """アスペクト比を維持したまま推論用 RGB 画像を幅 640px 以下へ縮小する。

        Args:
            mirrored_bgr: 鏡像反転・クロップ済みの入力 BGR 画像配列。
        """
        fh, fw = mirrored_bgr.shape[:2]
        if fw > self.INFER_MAX_WIDTH:
            scale = self.INFER_MAX_WIDTH / fw
            new_h = max(1, int(round(fh * scale)))
            small_bgr = cv2.resize(
                mirrored_bgr, (self.INFER_MAX_WIDTH, new_h), interpolation=cv2.INTER_LINEAR
            )
        else:
            small_bgr = mirrored_bgr
        return cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)

    def _detect_solutions(self, rgb: np.ndarray) -> list[_RawCandidate]:
        """旧 mp.solutions.hands バックエンドで人差し指先と21関節候補を検出する。

        Args:
            rgb: 推論用に縮小・RGB 変換済みのフレーム画像。
        """
        candidates: list[_RawCandidate] = []
        result = self._hands.process(rgb)
        if not (result.multi_hand_landmarks and result.multi_handedness):
            return candidates

        for lm_list, hand_info in zip(result.multi_hand_landmarks, result.multi_handedness):
            raw_label = str(hand_info.classification[0].label)
            side: HandSide = "left" if raw_label.lower() == "left" else "right"
            tip, pip = lm_list.landmark[8], lm_list.landmark[6]
            pts = tuple((float(lm.x), float(lm.y)) for lm in lm_list.landmark)
            candidates.append((side, float(tip.x), float(tip.y), tip.y < pip.y, raw_label, pts))
        return candidates

    def _detect_tasks(self, rgb: np.ndarray, timestamp_ms: int) -> list[_RawCandidate]:
        """MediaPipe Tasks HandLandmarker（VIDEO モード）で人差し指先と21関節候補を検出する。

        Args:
            rgb: 推論用に縮小・RGB 変換済みのフレーム画像。
            timestamp_ms: VIDEO モード用の単調増加タイムスタンプ（ミリ秒）。
        """
        if timestamp_ms <= self._last_ts_ms:
            timestamp_ms = self._last_ts_ms + 1
        self._last_ts_ms = timestamp_ms

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(mp_image, timestamp_ms)
        candidates: list[_RawCandidate] = []

        for idx, landmarks in enumerate(result.hand_landmarks):
            tip, pip = landmarks[8], landmarks[6]
            side: HandSide = "left" if tip.x < 0.5 else "right"
            raw_label = "Unknown"
            if idx < len(result.handedness) and result.handedness[idx]:
                raw_label = str(result.handedness[idx][0].category_name)
                if raw_label.lower() == "right":
                    side = "left"
                elif raw_label.lower() == "left":
                    side = "right"
            pts = tuple((float(lm.x), float(lm.y)) for lm in landmarks)
            candidates.append((side, float(tip.x), float(tip.y), tip.y < pip.y, raw_label, pts))
        return candidates

    @staticmethod
    def _assign_candidates(candidates: list[_RawCandidate]) -> dict[HandSide, _RawCandidate]:
        """両手検出時は画面 X 座標の左右で確定割り当てし、交差時でも入れ替わらないようにする。

        Args:
            candidates: MediaPipe から抽出された検出候補リスト（最大2手）。
        """
        assigned: dict[HandSide, _RawCandidate] = {}
        if len(candidates) >= 2:
            ordered = sorted(candidates[:2], key=lambda item: item[1])
            assigned["left"] = ("left", *ordered[0][1:])
            assigned["right"] = ("right", *ordered[1][1:])
        elif len(candidates) == 1:
            assigned[candidates[0][0]] = candidates[0]
        return assigned

    def _smooth_fingers(
        self, assigned: dict[HandSide, _RawCandidate]
    ) -> tuple[dict[HandSide, FingerState], list[HandDebugInfo]]:
        """EMA 平滑化を適用して左右 FingerState とデバッグ用詳細一覧を構築する。

        Args:
            assigned: 左右それぞれの側へ割り当て済みの検出候補辞書。
        """
        output: dict[HandSide, FingerState] = {}
        debug_hands: list[HandDebugInfo] = []
        for side in ("left", "right"):
            if side in assigned:
                _, raw_x, raw_y, active, raw_label, pts = assigned[side]
                rx, ry = clamp(raw_x, 0.0, 1.0), clamp(raw_y, 0.0, 1.0)
                if side in self._prev:
                    px, py = self._prev[side]
                    sx, sy = px + self._smoothing * (rx - px), py + self._smoothing * (ry - py)
                else:
                    sx, sy = rx, ry
                self._prev[side] = (sx, sy)
                output[side] = FingerState(x=sx, y=sy, active=active, detected=True)
                debug_hands.append(HandDebugInfo(side, raw_label, pts, active, (rx, ry), (sx, sy)))
            else:
                self._prev.pop(side, None)
                output[side] = FingerState(x=0.0, y=0.0, active=False, detected=False)
        return output, debug_hands

    def process(self, mirrored_bgr: np.ndarray, timestamp_ms: int) -> dict[HandSide, FingerState]:
        """鏡像 BGR 画像から左右の FingerState を推論・平滑化し、デバッグ情報も更新する。

        Args:
            mirrored_bgr: 鏡像反転・アスペクト比調整済みのカメラ BGR フレーム。
            timestamp_ms: 推論順序を保証するための経過ミリ秒タイムスタンプ。
        """
        t0 = time.perf_counter()
        rgb = self._prepare_inference_rgb(mirrored_bgr)
        h, w = rgb.shape[:2]
        candidates = (
            self._detect_solutions(rgb)
            if self._backend == "solutions"
            else self._detect_tasks(rgb, timestamp_ms)
        )
        output, debug_hands = self._smooth_fingers(self._assign_candidates(candidates))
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
    "DEFAULT_MODEL_PATH",
    "MODEL_URL",
    "FrameSource",
    "CameraStream",
    "NetworkCameraStream",
    "center_crop_cover",
    "open_camera",
    "ensure_hand_landmarker_model",
    "HandTracker",
]
