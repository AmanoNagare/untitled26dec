"""判定確定時の飛散パーティクル状態モデル。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ParticleEffect:
    """判定確定時に飛散するパーティクル（光粒・破片）の状態。"""

    x: float
    y: float
    vx: float
    vy: float
    color: tuple[int, int, int]
    start_time: float
    duration: float
    size: float
    shard: bool = False
