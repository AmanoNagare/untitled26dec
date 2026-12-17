"""プレイ実行に必要なステージの全譜面データとタイミング設定。"""

from __future__ import annotations

from dataclasses import dataclass

from untitled26dec.domain.constants import COLOR_LEFT_CYAN
from untitled26dec.domain.models.gate_spec import GateSpec
from untitled26dec.domain.models.tunnel_spec import TunnelSpec


@dataclass(frozen=True)
class StageData:
    """プレイ実行に必要なステージの全譜面データとタイミング設定。"""

    stage_id: str
    duration_sec: float
    lead_time_sec: float
    gates: list[GateSpec]
    tunnels: list[TunnelSpec]
    title: str = ""
    order: int = 100
    accent_color: tuple[int, int, int] = COLOR_LEFT_CYAN
    difficulty_level: int = 0
    lead_in_sec: float = 0.0

    def __post_init__(self) -> None:
        if not self.title:
            default_title = self.stage_id.replace("_", " ").replace("-", " ").upper()
            object.__setattr__(self, "title", default_title)
