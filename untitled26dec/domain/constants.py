"""ドメイン層全体で共有するタイミング定数・カラーパレット・型エイリアス。"""

from __future__ import annotations

from typing import Literal

STAGE_ORDER: tuple[str, ...] = ("easy", "normal", "hard")
MIN_LEAD_TIME_SEC = 1.8
MIN_AUTO_LEAD_IN_SEC = 2.0
DEFAULT_LEAD_IN_SEC = 2.5
DEFAULT_OUTRO_SEC = 2.0

COLOR_BG_DARK = (10, 13, 20)
COLOR_PANEL_BG = (18, 22, 32)
COLOR_PANEL_BG_HOVER = (28, 35, 50)
COLOR_PANEL_BORDER = (72, 84, 108)
COLOR_TEXT_PRIMARY = (242, 246, 255)
COLOR_TEXT_SECONDARY = (150, 162, 184)
COLOR_TEXT_MUTED = (108, 118, 138)

COLOR_LEFT_CYAN = (60, 235, 255)
COLOR_RIGHT_MAGENTA = (255, 75, 215)
COLOR_EMERALD = (65, 235, 135)
COLOR_AMBER = (255, 185, 45)
COLOR_CRIMSON = (255, 70, 85)
COLOR_WHITE = (245, 248, 255)
COLOR_DIM = (100, 108, 126)

CUSTOM_STAGE_ACCENTS: tuple[tuple[int, int, int], ...] = (
    (95, 205, 255),
    (190, 125, 255),
    (255, 115, 195),
    (80, 230, 190),
    (255, 160, 90),
)

JudgeKind = Literal["pending", "clean", "near", "miss"]
TunnelLiveZone = Literal["idle", "clean", "near", "outside", "miss"]
HandSide = Literal["left", "right"]
GameState = Literal["menu", "playing", "result"]
