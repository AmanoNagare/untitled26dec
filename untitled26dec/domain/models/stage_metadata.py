"""メニューカード表示・並び替え用ステージ概要メタデータ。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class StageMetadata:
    """メニューカード表示・並び替えに使うステージ概要メタデータ。"""

    stage_id: str
    title: str
    subtitle: str
    order: int
    accent_color: tuple[int, int, int]
    difficulty_level: int = 0
    gate_count: int = 0
    tunnel_count: int = 0
    duration_sec: float = 0.0
    path: Path | None = None
