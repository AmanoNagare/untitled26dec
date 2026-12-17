"""画面状態（menu / playing / result）の遷移イベント定義。"""

from __future__ import annotations

from dataclasses import dataclass

from untitled26dec.domain.constants import GameState


@dataclass(frozen=True)
class StateChangedEvent:
    """画面状態（menu / playing / result）が遷移した際に発行されるイベント。"""

    previous_state: GameState
    new_state: GameState
    stage_id: str
    timestamp: float
