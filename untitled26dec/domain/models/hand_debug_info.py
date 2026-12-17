"""F3 デバッグ表示用の片手ぶん MediaPipe 認識詳細モデル。"""

from __future__ import annotations

from dataclasses import dataclass

from untitled26dec.domain.constants import HandSide


@dataclass(frozen=True)
class HandDebugInfo:
    """F3 デバッグ表示用に保持する片手ぶんの MediaPipe 認識詳細データ。"""

    side: HandSide
    raw_label: str
    landmarks: tuple[tuple[float, float], ...]
    active: bool
    raw_tip: tuple[float, float]
    smoothed_tip: tuple[float, float]
