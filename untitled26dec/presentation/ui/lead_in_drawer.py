"""開始前リードインの待機パルスリングとカウントダウンバー描画ヘルパー。"""

from __future__ import annotations

import math

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import (
    COLOR_DIM, COLOR_LEFT_CYAN, COLOR_RIGHT_MAGENTA, COLOR_WHITE, HandSide,
)
from untitled26dec.domain.math_utils import clamp
from untitled26dec.domain.models import FingerState


def draw_lead_in_rings(surf: pygame.Surface, fingers: dict[HandSide, FingerState], fade: float, pulse: float, w: int, h: int) -> None:
    """左右の手を構える目安となるパルスリングを描画する。"""
    base_r = max(24, int(min(w, h) * 0.048))
    for side, norm_x, color in (("left", 0.30, COLOR_LEFT_CYAN), ("right", 0.70, COLOR_RIGHT_MAGENTA)):
        cx, cy = int(norm_x * w), int(0.52 * h)
        if fingers[side].detected and fingers[side].active:
            pygame.draw.circle(surf, (*color, int(46 * fade)), (cx, cy), base_r)
            pygame.draw.circle(surf, (*color, int(220 * fade)), (cx, cy), base_r, 3)
            pygame.draw.circle(surf, (*COLOR_WHITE, int(190 * fade)), (cx, cy), 5)
        else:
            ring_r = int(base_r * (1.0 + 0.12 * pulse))
            ring_a = int((95 + 55 * pulse) * fade)
            pygame.draw.circle(surf, (*color, ring_a), (cx, cy), ring_r, 2)
            pygame.draw.circle(surf, (*color, int(130 * fade)), (cx, cy), 4)


def draw_lead_in_countdown(surf: pygame.Surface, rem_ratio: float, fade: float, w: int, h: int) -> None:
    """中央に向かって縮むカウントダウンバーと3点リズムドットを描画する。"""
    bar_max_w = int(w * 0.28)
    bar_w = max(2, int(bar_max_w * rem_ratio))
    bar_y = int(h * 0.74)
    bg_rect = pygame.Rect((w - bar_max_w) // 2, bar_y, bar_max_w, 5)
    fg_rect = pygame.Rect((w - bar_w) // 2, bar_y, bar_w, 5)
    pygame.draw.rect(surf, (70, 80, 100, int(130 * fade)), bg_rect, border_radius=3)
    pygame.draw.rect(surf, (*COLOR_WHITE, int(225 * fade)), fg_rect, border_radius=3)

    prog = 1.0 - rem_ratio
    for i in range(3):
        lit = prog >= (i + 1) / 3.5
        col = COLOR_WHITE if lit else COLOR_DIM
        alpha = int((230 if lit else 120) * fade)
        pos = (w // 2 + (i - 1) * 20, bar_y - 16)
        pygame.draw.circle(surf, (*col, alpha), pos, 4 if lit else 3)


def draw_lead_in_indicator(surf: pygame.Surface, engine: SlalomGameEngine, fingers: dict[HandSide, FingerState], now_perf: float, w: int, h: int) -> None:
    """プレイ開始直後の準備区間において、ノンバーバル待機リングとカウントダウンバーを描画する。"""
    if not engine.is_in_lead_in: return
    lead_in = max(1e-4, engine.stage.lead_in_sec)
    remaining = engine.lead_in_remaining
    rem_ratio = clamp(remaining / lead_in, 0.0, 1.0)
    fade = clamp(remaining / 0.30, 0.0, 1.0)
    pulse = 0.5 + 0.5 * math.sin(now_perf * 6.5)
    draw_lead_in_rings(surf, fingers, fade, pulse, w, h)
    draw_lead_in_countdown(surf, rem_ratio, fade, w, h)
