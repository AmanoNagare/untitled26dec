"""1タイミングぶんのゲート仕様値オブジェクト。"""

from __future__ import annotations

from dataclasses import dataclass

from untitled26dec.domain.models.gate_side_spec import GateSideSpec


@dataclass(frozen=True)
class GateSpec:
    """1タイミングぶんのゲート定義（片手のみの場合は反対側が None）。"""

    index: int
    time_sec: float
    left: GateSideSpec | None
    right: GateSideSpec | None
