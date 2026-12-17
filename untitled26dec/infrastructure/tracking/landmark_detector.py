"""MediaPipe 推論用の画像縮小・バックエンド検出・左右候補割り当てヘルパー。"""

from __future__ import annotations

from typing import Any

import cv2
import mediapipe as mp
import numpy as np

from untitled26dec.domain.constants import HandSide

RawCandidate = tuple[HandSide, float, float, bool, str, tuple[tuple[float, float], ...]]


def prepare_inference_rgb(mirrored_bgr: np.ndarray, max_width: int = 640) -> np.ndarray:
    """アスペクト比を維持したまま推論用 RGB 画像を幅 max_width 以下へ縮小する。"""
    fh, fw = mirrored_bgr.shape[:2]
    if fw > max_width:
        new_h = max(1, int(round(fh * (max_width / fw))))
        small_bgr = cv2.resize(mirrored_bgr, (max_width, new_h), interpolation=cv2.INTER_LINEAR)
    else: small_bgr = mirrored_bgr
    return cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)


def detect_solutions(hands: Any, rgb: np.ndarray) -> list[RawCandidate]:
    """旧 mp.solutions.hands バックエンドで人差し指先と21関節候補を検出する。"""
    candidates: list[RawCandidate] = []
    result = hands.process(rgb)
    if not (result.multi_hand_landmarks and result.multi_handedness): return candidates

    for lm_list, hand_info in zip(result.multi_hand_landmarks, result.multi_handedness):
        raw_label = str(hand_info.classification[0].label)
        side: HandSide = "left" if raw_label.lower() == "left" else "right"
        tip, pip = lm_list.landmark[8], lm_list.landmark[6]
        pts = tuple((float(lm.x), float(lm.y)) for lm in lm_list.landmark)
        candidates.append((side, float(tip.x), float(tip.y), tip.y < pip.y, raw_label, pts))
    return candidates


def detect_tasks(landmarker: Any, rgb: np.ndarray, timestamp_ms: int) -> list[RawCandidate]:
    """MediaPipe Tasks HandLandmarker（VIDEO モード）で人差し指先と21関節候補を検出する。"""
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    result = landmarker.detect_for_video(mp_image, timestamp_ms)
    candidates: list[RawCandidate] = []

    for idx, landmarks in enumerate(result.hand_landmarks):
        tip, pip = landmarks[8], landmarks[6]
        side: HandSide = "left" if tip.x < 0.5 else "right"
        raw_label = "Unknown"
        if idx < len(result.handedness) and result.handedness[idx]:
            raw_label = str(result.handedness[idx][0].category_name)
            if raw_label.lower() == "right": side = "left"
            elif raw_label.lower() == "left": side = "right"
        pts = tuple((float(lm.x), float(lm.y)) for lm in landmarks)
        candidates.append((side, float(tip.x), float(tip.y), tip.y < pip.y, raw_label, pts))
    return candidates


def assign_candidates(candidates: list[RawCandidate]) -> dict[HandSide, RawCandidate]:
    """両手検出時は画面 X 座標の左右で確定割り当てし、交差時でも入れ替わらないようにする。"""
    assigned: dict[HandSide, RawCandidate] = {}
    if len(candidates) >= 2:
        ordered = sorted(candidates[:2], key=lambda item: item[1])
        assigned["left"] = ("left", *ordered[0][1:])
        assigned["right"] = ("right", *ordered[1][1:])
    elif len(candidates) == 1: assigned[candidates[0][0]] = candidates[0]
    return assigned
