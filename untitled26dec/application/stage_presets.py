"""組み込み3ステージ（EASY / NORMAL / HARD）譜面プリセットの再エクスポートファサード。"""

from untitled26dec.application.stages.preset_builders import (
    DEFAULT_OUTRO_SEC, HandSide, clamp, compute_duration_sec, make_gate, make_tunnel, round_coord,
)
from untitled26dec.application.stages.preset_easy import generate_easy
from untitled26dec.application.stages.preset_hard import generate_hard
from untitled26dec.application.stages.preset_normal import generate_normal

__all__ = [
    "DEFAULT_OUTRO_SEC", "HandSide", "clamp", "round_coord", "compute_duration_sec",
    "make_gate", "make_tunnel", "generate_easy", "generate_normal", "generate_hard",
]
