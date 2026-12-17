"""ステージ選択と開始操作を扱うメニュー画面状態。"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import COLOR_LEFT_CYAN, GameState, HandSide
from untitled26dec.domain.models import FingerState, StageMetadata, UIButtonSpec
from untitled26dec.presentation.states.screen_state import ScreenState, _NUMBER_KEYS
from untitled26dec.presentation.widgets import HoverUIController, build_stage_card_buttons

if TYPE_CHECKING: from untitled26dec.presentation.renderer import SlalomRenderer


class MenuState(ScreenState):
    """ステージ選択と開始操作を扱うメニュー画面状態。"""

    name: GameState = "menu"

    def get_buttons(self, engine: SlalomGameEngine, stages: list[StageMetadata]) -> list[UIButtonSpec]:
        """動的ステージカード群と START ボタンを生成する。"""
        buttons = build_stage_card_buttons(stages, engine.stage.stage_id)
        buttons.append(UIButtonSpec("action:start", "START", (0.37, 0.67, 0.26, 0.115), COLOR_LEFT_CYAN))
        return buttons

    def handle_action(self, action_id: str, engine: SlalomGameEngine, hover_ui: HoverUIController, now_perf: float) -> None:
        """ステージカード選択またはプレイ開始アクションを処理する。"""
        if action_id.startswith("stage:"): engine.select_stage(action_id.split(":", 1)[1])
        elif action_id == "action:start":
            engine.start_game(now_perf=now_perf)
            hover_ui.clear(now_perf)

    def handle_keydown(self, key: int, engine: SlalomGameEngine, hover_ui: HoverUIController, stages: list[StageMetadata], now_perf: float) -> bool:
        """メニュー画面でのショートカット（Q/Esc で終了、Enter/Space で開始、1〜9 で選択）を処理する。"""
        if key in (pygame.K_q, pygame.K_ESCAPE): return False
        if key in (pygame.K_RETURN, pygame.K_SPACE):
            self.handle_action("action:start", engine, hover_ui, now_perf)
            return True
        if key in _NUMBER_KEYS:
            idx = _NUMBER_KEYS.index(key)
            if idx < len(stages): engine.select_stage(stages[idx].stage_id)
        return True

    def render_foreground(self, renderer: SlalomRenderer, overlay: pygame.Surface, engine: SlalomGameEngine, fingers: dict[HandSide, FingerState], buttons: list[UIButtonSpec], hover_progress: dict[str, float], mouse_norm: tuple[float, float] | None, lead_time: float, now_perf: float, w: int, h: int) -> None:
        """メニュー UI と指カーソルを描画する。"""
        del lead_time, now_perf
        renderer._draw_menu(overlay, engine, buttons, hover_progress, mouse_norm, w, h)
        renderer._draw_finger_cursors(overlay, engine, fingers, w, h)
