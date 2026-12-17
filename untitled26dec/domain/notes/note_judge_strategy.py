"""ノーツ判定ストラテジーの抽象基底クラス定義。"""

from __future__ import annotations

from abc import ABC, abstractmethod

from untitled26dec.domain.constants import HandSide
from untitled26dec.domain.models.finger_state import FingerState


class NoteJudgeStrategy(ABC):
    """1種類のノーツに対する毎フレーム更新・終了時確定の抽象戦略クラス。"""

    @abstractmethod
    def update(self, elapsed: float, fingers: dict[HandSide, FingerState], now_perf: float) -> None:
        """現在の経過時刻と指状態から対象ノーツの判定を進める。"""

    @abstractmethod
    def finalize_remaining(self, now_perf: float) -> None:
        """ステージ終了時に未確定のノーツをすべて最終判定へ確定させる。"""
