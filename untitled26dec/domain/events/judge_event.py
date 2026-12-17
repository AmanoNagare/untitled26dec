"""ゲートまたはトンネルの判定確定イベント定義。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from untitled26dec.domain.constants import HandSide, JudgeKind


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
