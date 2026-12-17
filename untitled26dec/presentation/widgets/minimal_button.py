"""ホバー充填ゲージ付きのミニマル操作ボタン（START / RETRY / MENU）描画ヘルパー。"""

from __future__ import annotations

from collections.abc import Callable

import pygame

from untitled26dec.domain.constants import (
    COLOR_PANEL_BG, COLOR_PANEL_BG_HOVER, COLOR_PANEL_BORDER, COLOR_TEXT_PRIMARY,
)
from untitled26dec.domain.models import UIButtonSpec
from untitled26dec.presentation.widgets.hover_ui_controller import HoverUIController

FontFactory = Callable[[int, bool], pygame.font.Font]


def draw_minimal_button(surf: pygame.Surface, btn: UIButtonSpec, progress: float, mouse_norm: tuple[float, float] | None, font_factory: FontFactory, w: int, h: int, compact: bool) -> None:
    """ホバー充填ゲージ付きのミニマル操作ボタン（START / RETRY / MENU）を描画する。"""
    rx, ry, rw, rh = btn.rect
    rect = pygame.Rect(int(rx * w), int(ry * h), int(rw * w), int(rh * h))
    mouse_over = mouse_norm is not None and HoverUIController._contains(btn.rect, mouse_norm[0], mouse_norm[1])
    radius = 8 if compact else 12
    active_hover = mouse_over or progress > 0.01

    bg = COLOR_PANEL_BG_HOVER if active_hover else COLOR_PANEL_BG
    pygame.draw.rect(surf, (*bg, 175 if compact else 210), rect, border_radius=radius)

    if progress > 0.005:
        fill_rect = pygame.Rect(rect.left, rect.top, max(4, int(rect.width * progress)), rect.height)
        pygame.draw.rect(surf, (*btn.accent, 82), fill_rect, border_radius=radius)
        bar_h = 3 if compact else 4
        bar_w = max(2, int((rect.width - 12) * progress))
        bar_rect = pygame.Rect(rect.left + 6, rect.bottom - bar_h - 3, bar_w, bar_h)
        pygame.draw.rect(surf, (*btn.accent, 240), bar_rect, border_radius=2)

    border_col = btn.accent if active_hover else COLOR_PANEL_BORDER
    pygame.draw.rect(surf, (*border_col, 220), rect, width=2 if active_hover else 1, border_radius=radius)

    label_size = max(12, int(h * 0.019)) if compact else max(18, int(h * 0.032))
    label_s = font_factory(label_size, True).render(btn.label, True, COLOR_TEXT_PRIMARY)
    surf.blit(label_s, label_s.get_rect(center=rect.center))
