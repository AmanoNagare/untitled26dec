"""トンネル経路上の1中継点値オブジェクト。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TunnelWaypoint:
    """トンネル経路上の1中継点（進捗率 t と正規化座標 x, y）。"""

    t: float
    x: float
    y: float
