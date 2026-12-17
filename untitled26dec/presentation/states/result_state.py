"""ステージ完了後のリザルト表示と RETRY / MENU 選択を扱う画面状態。"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import COLOR_EMERALD, COLOR_WHITE, GameState, HandSide
from untitled26dec.domain.models import FingerState, StageMetadata, UIButtonSpec
from untitled26dec.presentation.states.screen_state import ScreenState, _NUMBER_KEYS
from untitled26dec.presentation.widgets import HoverUIController

if TYPE_CHECKING: from untitled26dec.presentation.renderer import SlalomRenderer


class ResultState(ScreenState):
    """ステージ完了後のリザルト表示と RETRY / MENU 選択を扱う画面状態。"""

    name: GameState = "result"

    def get_buttons(self, engine: SlalomGameEngine, stages: list[StageMetadata]) -> list[UIButtonSpec]:
        """リザルト画面の RETRY / MENU ボタン（手を下げすぎず操作しやすい中下段配置）を生成する。"""
        del engine, stages
        retry_btn = UIButtonSpec("action:retry", "RETRY", (0.29, 0.645, 0.19, 0.095), COLOR_EMERALD)
        menu_btn = UIButtonSpec("action:menu", "MENU", (0.52, 0.645, 0.19, 0.095), COLOR_WHITE)
        return [retry_btn, menu_btn]

    def handle_action(self, action_id: str, engine: SlalomGameEngine, hover_ui: HoverUIController, now_perf: float) -> None:
        """リトライ・メニュー復帰・他ステージ即時開始アクションを実行する。"""
        if action_id == "action:retry":
            engine.reset(now_perf=now_perf)
            hover_ui.clear(now_perf)
        elif action_id == "action:menu":
            engine.return_to_menu()
            hover_ui.clear(now_perf)
        elif action_id.startswith("stage:"):
            engine.reset(action_id.split(":", 1)[1], now_perf=now_perf)
            hover_ui.clear(now_perf)

    def handle_keydown(self, key: int, engine: SlalomGameEngine, hover_ui: HoverUIController, stages: list[StageMetadata], now_perf: float) -> bool:
        """リザルト画面でのキー操作（Q 終了 / Esc メニュー / R リトライ / 1〜9 ステージ切替）を処理する。"""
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
        """リザルトパネルと指カーソルを描画する。"""
        del lead_time, now_perf
        renderer._draw_result_panel(overlay, engine, buttons, hover_progress, mouse_norm, w, h)
        renderer._draw_finger_cursors(overlay, engine, fingers, w, h)
