"""1ゲートの実行時状態モデル。"""

from __future__ import annotations

from dataclasses import dataclass

from untitled26dec.domain.models.gate_side_runtime import GateSideRuntime
from untitled26dec.domain.models.gate_spec import GateSpec


@dataclass
class GateRuntime:
    """1ゲートの実行時状態（左右それぞれの GateSideRuntime を保持）。"""

    spec: GateSpec
    left: GateSideRuntime | None = None
    right: GateSideRuntime | None = None

    def __post_init__(self) -> None:
        if self.spec.left is not None and self.left is None: self.left = GateSideRuntime()
        if self.spec.right is not None and self.right is None: self.right = GateSideRuntime()
