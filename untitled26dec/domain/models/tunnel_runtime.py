"""連続追従トンネルの実行時状態モデル。"""

from __future__ import annotations

from dataclasses import dataclass

from untitled26dec.domain.constants import JudgeKind, TunnelLiveZone
from untitled26dec.domain.models.tunnel_spec import TunnelSpec


@dataclass
class TunnelRuntime:
    """連続追従トンネルの実行時状態（進入・外縁接触・離脱時間の累積）。"""

    spec: TunnelSpec
    judge: JudgeKind = "pending"
    live_zone: TunnelLiveZone = "idle"
    entered: bool = False
    touched_edge: bool = False
    had_brief_exit: bool = False
    outside_streak: float = 0.0
    total_outside: float = 0.0
    last_eval_elapsed: float | None = None
    judged_at: float | None = None
