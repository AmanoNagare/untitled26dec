"""動的ステージカードグリッド配置・難易度ドット・ステージカード描画ヘルパー。"""

from __future__ import annotations

from collections.abc import Callable

import pygame

from untitled26dec.domain.constants import (
    COLOR_AMBER, COLOR_CRIMSON, COLOR_DIM, COLOR_EMERALD, COLOR_PANEL_BG,
    COLOR_PANEL_BG_HOVER, COLOR_PANEL_BORDER, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, STAGE_ORDER,
)
from untitled26dec.domain.models import StageMetadata, UIButtonSpec
from untitled26dec.presentation.widgets.hover_ui_controller import HoverUIController

FontFactory = Callable[[int, bool], pygame.font.Font]


def _stage_card_grid_metrics(count: int) -> tuple[int, float, float, float, float, float]:
    """ステージ件数に応じたグリッド配置パラメータ (cols, w, h, gap_x, gap_y, top) を返す。"""
    if count <= 3: return count, 0.20, 0.21, 0.032, 0.0, 0.37
    if count <= 6: return 3, 0.20, 0.145, 0.030, 0.025, 0.315
    return 4, 0.18, 0.13, 0.022, 0.022, 0.30


def build_stage_card_buttons(stages: list[StageMetadata], selected_stage_id: str) -> list[UIButtonSpec]:
    """任意件数のステージメタデータを中央揃えグリッドの UIButtonSpec 一覧へ変換する。"""
    count = len(stages)
    if count == 0: return []

    cols, card_w, card_h, gap_x, gap_y, area_top = _stage_card_grid_metrics(count)
    rows = [stages[i : i + cols] for i in range(0, count, cols)]
    buttons: list[UIButtonSpec] = []

    for row_idx, row in enumerate(rows):
        total_w = len(row) * card_w + max(0, len(row) - 1) * gap_x
        start_x = (1.0 - total_w) * 0.5
        y = area_top + row_idx * (card_h + gap_y)
        for col_idx, meta in enumerate(row):
            rect = (start_x + col_idx * (card_w + gap_x), y, card_w, card_h)
            is_sel = meta.stage_id == selected_stage_id
            btn = UIButtonSpec(f"stage:{meta.stage_id}", meta.title, rect, meta.accent_color, meta.subtitle, is_sel, meta.difficulty_level)
            buttons.append(btn)
    return buttons


def draw_difficulty_dots(surf: pygame.Surface, stage_id: str, start_x: int, center_y: int, accent_color: tuple[int, int, int] | None = None, difficulty_level: int | None = None) -> None:
    """ステージ難易度を示す3連ドット（カスタムステージは単色ビーコン）を描画する。"""
    dot_colors = (COLOR_EMERALD, COLOR_AMBER, COLOR_CRIMSON)
    if difficulty_level is not None and difficulty_level > 0:
        level = min(3, difficulty_level)
        active_color = accent_color or dot_colors[level - 1]
    elif stage_id in STAGE_ORDER:
        level = STAGE_ORDER.index(stage_id) + 1
        active_color = accent_color or dot_colors[level - 1]
    else:
        pygame.draw.circle(surf, (*(accent_color or COLOR_EMERALD), 240), (start_x + 16, center_y), 5)
        return

    for idx in range(3):
        cx = start_x + idx * 16
        if idx < level: pygame.draw.circle(surf, (*active_color, 240), (cx, center_y), 4)
        else: pygame.draw.circle(surf, (*COLOR_DIM, 160), (cx, center_y), 4, 1)


def draw_stage_card(surf: pygame.Surface, btn: UIButtonSpec, progress: float, mouse_norm: tuple[float, float] | None, font_factory: FontFactory, w: int, h: int) -> None:
    """メニュー画面のステージ選択カード（選択枠・ホバー進捗バー・タイトル）を描画する。"""
    rx, ry, rw, rh = btn.rect
    rect = pygame.Rect(int(rx * w), int(ry * h), int(rw * w), int(rh * h))
    mouse_over = mouse_norm is not None and HoverUIController._contains(btn.rect, mouse_norm[0], mouse_norm[1])

    highlighted = btn.selected or progress > 0.01
    bg = COLOR_PANEL_BG_HOVER if (mouse_over or highlighted) else COLOR_PANEL_BG
    pygame.draw.rect(surf, (*bg, 225 if highlighted else 195), rect, border_radius=12)

    border_col = btn.accent if highlighted else COLOR_PANEL_BORDER
    border_a = 230 if btn.selected else 165
    pygame.draw.rect(surf, (*border_col, border_a), rect, width=2 if highlighted else 1, border_radius=12)

    if progress > 0.005:
        bar_rect = pygame.Rect(rect.left + 8, rect.bottom - 11, int((rect.width - 16) * progress), 5)
        pygame.draw.rect(surf, (*btn.accent, 235), bar_rect, border_radius=3)

    dot_y = rect.top + int(rect.height * 0.24)
    if btn.difficulty_level > 0:
        for idx in range(3):
            cx = rect.centerx - 16 + idx * 16
            if idx < btn.difficulty_level: pygame.draw.circle(surf, (*btn.accent, 240), (cx, dot_y), 4)
            else: pygame.draw.circle(surf, (*COLOR_DIM, 140), (cx, dot_y), 4, 1)
    else: pygame.draw.circle(surf, (*btn.accent, 235), (rect.centerx, dot_y), 4)

    title_size = max(14, min(int(h * 0.032), int(rect.height * 0.24)))
    sub_size = max(10, min(int(h * 0.016), int(rect.height * 0.13)))
    title_s = font_factory(title_size, True).render(btn.label, True, COLOR_TEXT_PRIMARY)
    sub_s = font_factory(sub_size, False).render(btn.subtitle, True, COLOR_TEXT_SECONDARY)
    surf.blit(title_s, title_s.get_rect(center=(rect.centerx, rect.top + int(rect.height * 0.54))))
    surf.blit(sub_s, sub_s.get_rect(center=(rect.centerx, rect.top + int(rect.height * 0.77))))
