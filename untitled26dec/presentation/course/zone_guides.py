"""中心拡大フィルゲージおよび緑 (CLEAN) / オレンジ (NEAR) 矩形判定境界の描画ヘルパー。"""

from __future__ import annotations

import pygame

from untitled26dec.domain.constants import COLOR_AMBER, COLOR_EMERALD
from untitled26dec.domain.math_utils import clamp


def draw_center_fill_gauge(surf: pygame.Surface, cx: int, cy: int, half_w: int, half_h: int, progress: float, color: tuple[int, int, int], depth_alpha: float, border_radius: int) -> None:
    """枠の中心から相似形に拡大し、100% でジャスト到達を示す半透明フィルゲージを描画する。"""
    p = clamp(progress, 0.0, 1.0)
    if p <= 0.01: return
    fill_hw = max(2, int(round(half_w * p)))
    fill_hh = max(2, int(round(half_h * p)))
    fill_alpha = int(clamp((46 + 96 * (p ** 1.15)) * depth_alpha, 16, 152))
    inner_radius = max(1, int(round(border_radius * p)))
    fill_rect = pygame.Rect(cx - fill_hw, cy - fill_hh, fill_hw * 2, fill_hh * 2)
    pygame.draw.rect(surf, (*color, fill_alpha), fill_rect, border_radius=inner_radius)


def draw_judgement_zone_guides(surf: pygame.Surface, cx: int, cy: int, half_w: int, half_h: int, clean_ratio: float, depth_alpha: float, border_radius: int = 4, active_zone: str | None = None) -> None:
    """ノーツ枠内に緑（CLEAN）とオレンジ（NEAR）の正確な矩形判定境界を描画する。"""
    if half_w < 14 or half_h < 16: return

    inset = 2 if half_w >= 24 else 1
    outer_hw, outer_hh = max(6, half_w - inset), max(7, half_h - inset)
    outer_rect = pygame.Rect(cx - outer_hw, cy - outer_hh, outer_hw * 2, outer_hh * 2)
    outer_rad = max(1, border_radius - 1)
    near_focused = active_zone == "near"
    outer_w = 3 if near_focused else (2 if half_w >= 34 else 1)
    outer_alpha = int(clamp((220 if near_focused else 145) * depth_alpha, 28, 245))
    if near_focused:
        near_fill_a = int(clamp(50 * depth_alpha, 12, 64))
        pygame.draw.rect(surf, (*COLOR_AMBER, near_fill_a), outer_rect, border_radius=outer_rad)
    pygame.draw.rect(surf, (*COLOR_AMBER, outer_alpha), outer_rect, width=outer_w, border_radius=outer_rad)

    clean_hw = max(5, int(round(half_w * clean_ratio)))
    clean_hh = max(6, int(round(half_h * clean_ratio)))
    clean_rect = pygame.Rect(cx - clean_hw, cy - clean_hh, clean_hw * 2, clean_hh * 2)
    clean_rad = max(1, int(round(border_radius * clean_ratio)))
    clean_focused = active_zone == "clean"
    inner_w = 3 if clean_focused else 2
    inner_alpha = int(clamp((235 if clean_focused else 175) * depth_alpha, 38, 248))
    if clean_focused:
        clean_fill_a = int(clamp(56 * depth_alpha, 14, 72))
        pygame.draw.rect(surf, (*COLOR_EMERALD, clean_fill_a), clean_rect, border_radius=clean_rad)
    pygame.draw.rect(surf, (*COLOR_EMERALD, inner_alpha), clean_rect, width=inner_w, border_radius=clean_rad)

    if half_w >= 26:
        dot_col = COLOR_EMERALD if not near_focused else COLOR_AMBER
        dot_alpha = int(clamp(180 * depth_alpha, 35, 210))
        pygame.draw.circle(surf, (*dot_col, dot_alpha), (cx, cy), 3 if clean_focused else 2)
