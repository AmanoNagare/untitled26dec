"""インタラクティブ UI ボタン仕様値オブジェクト。"""

from __future__ import annotations

from dataclasses import dataclass

from untitled26dec.domain.constants import COLOR_WHITE


@dataclass(frozen=True)
class UIButtonSpec:
    """メニュー・プレイ中・リザルト画面に配置するインタラクティブボタン定義。"""

    button_id: str
    label: str
    rect: tuple[float, float, float, float]
    accent: tuple[int, int, int] = COLOR_WHITE
    subtitle: str = ""
    selected: bool = False
    difficulty_level: int = 0
