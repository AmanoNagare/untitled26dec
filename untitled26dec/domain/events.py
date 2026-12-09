"""ゲームエンジンが判定確定や画面遷移時に発行するドメインイベント定義。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from untitled26dec.domain.models import GameState, HandSide, JudgeKind


@dataclass(frozen=True)
class JudgeEvent:
    """ゲートまたはトンネルの判定が確定した際に発行されるイベント。"""

    note_kind: Literal["gate", "tunnel"]
    side: HandSide
    judge: JudgeKind
    x: float
    y: float
    width: float
    timestamp: float


@dataclass(frozen=True)
class StateChangedEvent:
    """画面状態（menu / playing / result）が遷移した際に発行されるイベント。"""

    previous_state: GameState
    new_state: GameState
    stage_id: str
    timestamp: float
