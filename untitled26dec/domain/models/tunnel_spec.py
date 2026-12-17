"""連続追従トンネル仕様および経路上サンプリングモデル。"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field

from untitled26dec.domain.constants import HandSide
from untitled26dec.domain.math_utils import catmull_rom, clamp
from untitled26dec.domain.models.tunnel_waypoint import TunnelWaypoint


@dataclass(frozen=True)
class TunnelSpec:
    """連続追従トンネルの仕様定義と経路上サンプリング機能。"""

    index: int
    start_time: float
    end_time: float
    side: HandSide
    width: float
    path: list[TunnelWaypoint]
    _waypoint_ts: tuple[float, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        ts = tuple(wp.t for wp in self.path)
        object.__setattr__(self, "_waypoint_ts", ts)

    def sample(self, u: float) -> tuple[float, float]:
        """トンネル経路上の中心座標 (x, y) を補間して返す（二分探索 O(log M)）。"""
        u = clamp(u, 0.0, 1.0)
        pts = self.path
        if len(pts) == 1: return pts[0].x, pts[0].y

        seg_idx = min(max(0, bisect_right(self._waypoint_ts, u) - 1), len(pts) - 2)
        p1, p2 = pts[seg_idx], pts[seg_idx + 1]
        span = max(1e-6, p2.t - p1.t)
        local_t = clamp((u - p1.t) / span, 0.0, 1.0)
        if len(pts) == 2: return (p1.x + (p2.x - p1.x) * local_t, p1.y + (p2.y - p1.y) * local_t)

        p0 = pts[max(0, seg_idx - 1)]
        p3 = pts[min(len(pts) - 1, seg_idx + 2)]
        x = catmull_rom(p0.x, p1.x, p2.x, p3.x, local_t)
        y = catmull_rom(p0.y, p1.y, p2.y, p3.y, local_t)
        return clamp(x, 0.0, 1.0), clamp(y, 0.0, 1.0)

    def sample_at_time(self, time_sec: float) -> tuple[float, float]:
        """指定したステージ経過時刻におけるトンネル中心座標 (x, y) を返す。"""
        duration = max(1e-6, self.end_time - self.start_time)
        return self.sample((time_sec - self.start_time) / duration)
