"""波紋リング・パーティクル・ミス画面ビネット演出の描画ヘルパー。"""

from __future__ import annotations

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import COLOR_CRIMSON
from untitled26dec.domain.math_utils import clamp


def draw_effects(surf: pygame.Surface, engine: SlalomGameEngine, now_perf: float, w: int, h: int) -> None:
    """判定確定時に発生する波紋リングとパーティクルを描画する。"""
    for ripple in engine.ripples:
        t = clamp((now_perf - ripple.start_time) / ripple.duration, 0.0, 1.0)
        if ripple.blink and int(now_perf * 24) % 2 == 0: continue
        radius = max(4, int((0.18 + 0.82 * t) * ripple.max_radius * w))
        rgba = (*ripple.color, int((1.0 - t) * 215))
        center = (int(ripple.x * w), int(ripple.y * h))
        width = max(1, int((1.0 - t) * 4))
        pygame.draw.circle(surf, rgba, center, radius, width)

    for p in engine.particles:
        t = clamp((now_perf - p.start_time) / p.duration, 0.0, 1.0)
        dt = now_perf - p.start_time
        px, py = int((p.x + p.vx * dt) * w), int((p.y + p.vy * dt) * h)
        size = max(1, int(p.size * (1.0 - t)))
        rgba = (*p.color, int((1.0 - t) * 235))
        if p.shard:
            tri = [(px, py - size), (px + size, py + size // 2), (px - size, py + size)]
            pygame.draw.polygon(surf, rgba, tri)
        else: pygame.draw.circle(surf, rgba, (px, py), size)


def draw_miss_vignette(surf: pygame.Surface, engine: SlalomGameEngine, now_perf: float, w: int, h: int) -> None:
    """ミス発生直後に画面外周を赤くフラッシュさせるビネット演出を描画する。"""
    rem = engine.miss_flash_until - now_perf
    if rem <= 0.0: return
    strength = clamp(rem / 0.30, 0.0, 1.0)
    border = max(14, int(min(w, h) * 0.04))
    rgba = (*COLOR_CRIMSON, int(115 * strength))
    pygame.draw.rect(surf, rgba, pygame.Rect(0, 0, w, border))
    pygame.draw.rect(surf, rgba, pygame.Rect(0, h - border, w, border))
    pygame.draw.rect(surf, rgba, pygame.Rect(0, border, border, h - 2 * border))
    pygame.draw.rect(surf, rgba, pygame.Rect(w - border, border, border, h - 2 * border))
