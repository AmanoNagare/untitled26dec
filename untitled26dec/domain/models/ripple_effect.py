"""判定確定時のリング波紋エフェクト状態モデル。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RippleEffect:
    """判定確定時に中心から広がるリング波紋エフェクトの状態。"""

    x: float
    y: float
    color: tuple[int, int, int]
    start_time: float
    duration: float
    max_radius: float
    blink: bool = False
