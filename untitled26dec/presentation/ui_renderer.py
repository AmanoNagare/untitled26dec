"""HUD・リードイン待機表示・指カーソル・メニュー・リザルト画面を描画するミックスイン。"""

from __future__ import annotations

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import HandSide, JudgeKind
from untitled26dec.domain.models import FingerState, UIButtonSpec
from untitled26dec.presentation.ui.hud_drawer import (
    draw_finger_cursors, draw_fps_badge, draw_top_timeline, judge_color,
)
from untitled26dec.presentation.ui.lead_in_drawer import draw_lead_in_indicator
from untitled26dec.presentation.ui.menu_drawer import draw_menu
from untitled26dec.presentation.ui.result_drawer import draw_result_panel


class UIRenderMixin:
    """メニュー・リザルト・プレイ中 HUD（リードイン・タイムライン・指カーソル・FPS）を描画するクラス。"""

    def _draw_lead_in_indicator(self, surf: pygame.Surface, engine: SlalomGameEngine, fingers: dict[HandSide, FingerState], now_perf: float, w: int, h: int) -> None:
        draw_lead_in_indicator(surf, engine, fingers, now_perf, w, h)

    def _draw_finger_cursors(self, surf: pygame.Surface, engine: SlalomGameEngine, fingers: dict[HandSide, FingerState], w: int, h: int) -> None:
        draw_finger_cursors(surf, engine, fingers, w, h)

    def _draw_top_timeline(self, surf: pygame.Surface, engine: SlalomGameEngine, w: int, h: int) -> None:
        del h
        draw_top_timeline(surf, engine, w)

    def _draw_menu(self, surf: pygame.Surface, engine: SlalomGameEngine, buttons: list[UIButtonSpec], hover_progress: dict[str, float], mouse_norm: tuple[float, float] | None, w: int, h: int) -> None:
        del engine
        draw_menu(surf, buttons, hover_progress, mouse_norm, self._font, self._render_text, w, h)  # type: ignore[attr-defined]

    def _draw_result_panel(self, surf: pygame.Surface, engine: SlalomGameEngine, buttons: list[UIButtonSpec], hover_progress: dict[str, float], mouse_norm: tuple[float, float] | None, w: int, h: int) -> None:
        draw_result_panel(surf, engine, buttons, hover_progress, mouse_norm, self._font, w, h)  # type: ignore[attr-defined]

    def _draw_fps_badge(self, surf: pygame.Surface, fps: float, w: int, h: int) -> None:
        draw_fps_badge(surf, self._render_text, fps, w, h)  # type: ignore[attr-defined]

    @staticmethod
    def _judge_color(judge: JudgeKind) -> tuple[int, int, int]:
        return judge_color(judge)
