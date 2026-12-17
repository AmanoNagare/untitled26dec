"""片手ぶんのゲート実行時状態モデル。"""

from __future__ import annotations

from dataclasses import dataclass

from untitled26dec.domain.constants import JudgeKind


@dataclass
class GateSideRuntime:
    """片手ぶんのゲート実行時状態（判定結果・最小正規化距離・確定時刻）。"""

    judge: JudgeKind = "pending"
    best_norm_dist: float = float("inf")
    judged_at: float | None = None
