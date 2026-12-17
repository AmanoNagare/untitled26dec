"""2.5D 透視投影座標算出および地平線・消失点マーク描画ヘルパー。"""

from __future__ import annotations

import pygame

from untitled26dec.domain.constants import MIN_LEAD_TIME_SEC

DEFAULT_LEAD_SEC = 2.0
PAST_VISIBLE_SEC = 0.30
BOOST_WINDOW_SEC = 0.25
VP_X = 0.50
VP_Y = 0.42


def project_point(gx: float, gy: float, dt_until_hit: float, lead_time: float = DEFAULT_LEAD_SEC) -> tuple[float, float, float]:
    """正規化座標 (gx, gy) と到達残り時間から 2.5D 透視投影座標と拡大率を算出する。"""
    lead = max(MIN_LEAD_TIME_SEC, lead_time)
    u = 1.0 - (dt_until_hit / lead)
    if u <= 0.0: scale = 0.20
    elif u <= 1.0: scale = 0.20 + 0.80 * (u ** 1.55)
    else: scale = 1.0 + (u - 1.0) * 1.10

    sx = VP_X + (gx - VP_X) * scale
    sy = VP_Y + (gy - VP_Y) * scale
    return sx, sy, scale


def draw_subtle_horizon(surf: pygame.Surface, w: int, h: int) -> None:
    """奥行き感の基準となる控えめな地平線と消失点マークを描画する。"""
    vp_x, vp_y = int(VP_X * w), int(VP_Y * h)
    pygame.draw.line(surf, (130, 145, 175, 42), (0, vp_y), (w, vp_y), 1)
    radius = max(5, int(min(w, h) * 0.012))
    pygame.draw.circle(surf, (140, 155, 185, 58), (vp_x, vp_y), radius, 1)
