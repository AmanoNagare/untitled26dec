"""片手ぶんのゲート定義値オブジェクト。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GateSideSpec:
    """片手ぶんのゲート定義（正規化座標 x, y と幅 width）。"""

    x: float
    y: float
    width: float
