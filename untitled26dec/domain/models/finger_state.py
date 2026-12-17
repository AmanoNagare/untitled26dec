"""片手の人差し指トラッキング状態モデル。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class FingerState:
    """片手の人差し指トラッキング状態（正規化座標・有効フラグ・検出状態）。"""

    x: float
    y: float
    active: bool
    detected: bool
