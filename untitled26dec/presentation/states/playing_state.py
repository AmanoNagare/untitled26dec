"""スラロームプレイ中の 2.5D コース描画と中断／リトライ操作を扱う画面状態。"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import COLOR_WHITE, GameState, HandSide
from untitled26dec.domain.models import FingerState, StageMetadata, UIButtonSpec
from untitled26dec.presentation.states.screen_state import ScreenState, _NUMBER_KEYS
from untitled26dec.presentation.widgets import HoverUIController

if TYPE_CHECKING: from untitled26dec.presentation.renderer import SlalomRenderer


class PlayingState(ScreenState):
    """スラロームプレイ中の 2.5D コース描画と中断／リトライ操作を扱う画面状態。"""

    name: GameState = "playing"

    def get_buttons(self, engine: SlalomGameEngine, stages: list[StageMetadata]) -> list[UIButtonSpec]:
        """右上のコンパクトな MENU 復帰ボタンを返す。"""
        del engine, stages
        return [UIButtonSpec("action:menu", "MENU", (0.885, 0.025, 0.095, 0.056), COLOR_WHITE)]

    def handle_action(self, action_id: str, engine: SlalomGameEngine, hover_ui: HoverUIController, now_perf: float) -> None:
        """メニュー復帰・リトライ・ステージ切替アクションを実行する。"""
        if action_id == "action:menu":
            engine.return_to_menu()
            hover_ui.clear(now_perf)
        elif action_id == "action:retry":
            engine.reset(now_perf=now_perf)
            hover_ui.clear(now_perf)
        elif action_id.startswith("stage:"):
            engine.reset(action_id.split(":", 1)[1], now_perf=now_perf)
            hover_ui.clear(now_perf)

    def handle_keydown(self, key: int, engine: SlalomGameEngine, hover_ui: HoverUIController, stages: list[StageMetadata], now_perf: float) -> bool:
        """プレイ中のキー操作（Q 終了 / Esc メニュー / R リトライ / 1〜9 ステージ切替）を処理する。"""
        if key == pygame.K_q: return False
        if key == pygame.K_ESCAPE:
            self.handle_action("action:menu", engine, hover_ui, now_perf)
            return True
        if key == pygame.K_r:
            self.handle_action("action:retry", engine, hover_ui, now_perf)
            return True
        if key in _NUMBER_KEYS:
            idx = _NUMBER_KEYS.index(key)
            if idx < len(stages):
                engine.reset(stages[idx].stage_id, now_perf=now_perf)
                hover_ui.clear(now_perf)
        return True

    def render_foreground(self, renderer: SlalomRenderer, overlay: pygame.Surface, engine: SlalomGameEngine, fingers: dict[HandSide, FingerState], buttons: list[UIButtonSpec], hover_progress: dict[str, float], mouse_norm: tuple[float, float] | None, lead_time: float, now_perf: float, w: int, h: int) -> None:
        """地平線・レール・トンネル・ゲート・リードイン・エフェクト・HUD を順に合成描画する。"""
        renderer._draw_subtle_horizon(overlay, w, h)
        renderer._draw_course_rails(overlay, engine, lead_time, w, h)
        renderer._draw_tunnels(overlay, engine, lead_time, now_perf, w, h)
        renderer._draw_gates(overlay, engine, lead_time, now_perf, w, h, fingers=fingers)
        renderer._draw_lead_in_indicator(overlay, engine, fingers, now_perf, w, h)
        renderer._draw_effects(overlay, engine, now_perf, w, h)
        renderer._draw_finger_cursors(overlay, engine, fingers, w, h)
        renderer._draw_miss_vignette(overlay, engine, now_perf, w, h)
        renderer._draw_top_timeline(overlay, engine, w, h)
        renderer._draw_difficulty_dots(overlay, engine, 28, 34)
        for btn in buttons:
            prog = hover_progress.get(btn.button_id, 0.0)
            renderer._draw_button(overlay, btn, prog, mouse_norm, w, h, compact=True)
