"""メニュー画面（タイトル・ステージカード群・START ボタン・ヒント）描画ヘルパー。"""

from __future__ import annotations

from collections.abc import Callable

import pygame

from untitled26dec.domain.constants import (
    COLOR_LEFT_CYAN, COLOR_RIGHT_MAGENTA, COLOR_TEXT_MUTED, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
)
from untitled26dec.domain.models import UIButtonSpec
from untitled26dec.presentation.widgets import draw_minimal_button, draw_stage_card

FontFactory = Callable[[int, bool], pygame.font.Font]
TextRenderer = Callable[[int, bool, str, tuple[int, int, int]], pygame.Surface]

_MENU_HINT = "HOLD INDEX FINGER OVER BUTTON (1.0s) OR CLICK   ·   KEYS 1-9 / ENTER / ESC"


def draw_menu(surf: pygame.Surface, buttons: list[UIButtonSpec], hover_progress: dict[str, float], mouse_norm: tuple[float, float] | None, font_factory: FontFactory, render_text: TextRenderer, w: int, h: int) -> None:
    """タイトルロゴ・動的ステージカード群・START ボタン・操作ヒントを描画する。"""
    title_surf = render_text(max(36, int(h * 0.080)), True, "Untitled26Dec", COLOR_TEXT_PRIMARY)
    title_rect = title_surf.get_rect(center=(w // 2, int(h * 0.145)))
    surf.blit(title_surf, title_rect)

    line_w = max(120, int(w * 0.14))
    line_y = title_rect.bottom + 10
    pygame.draw.line(surf, (*COLOR_LEFT_CYAN, 210), (w // 2 - line_w // 2, line_y), (w // 2 - 4, line_y), 2)
    pygame.draw.line(surf, (*COLOR_RIGHT_MAGENTA, 210), (w // 2 + 4, line_y), (w // 2 + line_w // 2, line_y), 2)

    sub_surf = render_text(max(13, int(h * 0.022)), False, "DUAL-FINGER SLALOM  ·  SELECT COURSE", COLOR_TEXT_SECONDARY)
    surf.blit(sub_surf, sub_surf.get_rect(center=(w // 2, line_y + 22)))

    for btn in buttons:
        prog = hover_progress.get(btn.button_id, 0.0)
        if btn.button_id.startswith("stage:"): draw_stage_card(surf, btn, prog, mouse_norm, font_factory, w, h)
        else: draw_minimal_button(surf, btn, prog, mouse_norm, font_factory, w, h, compact=False)

    hint_surf = render_text(max(12, int(h * 0.019)), False, _MENU_HINT, COLOR_TEXT_MUTED)
    surf.blit(hint_surf, hint_surf.get_rect(center=(w // 2, int(h * 0.90))))
