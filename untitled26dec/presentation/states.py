"""MENU / PLAYING / RESULT の各画面振る舞いを分離する State パターン実装。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.models import (
    COLOR_EMERALD,
    COLOR_LEFT_CYAN,
    COLOR_WHITE,
    FingerState,
    GameState,
    HandSide,
    StageMetadata,
    UIButtonSpec,
)
from untitled26dec.presentation.widgets import HoverUIController, build_stage_card_buttons

if TYPE_CHECKING:
    from untitled26dec.presentation.renderer import SlalomRenderer

# 数字キー 1〜9 によるステージ直接選択マッピング
_NUMBER_KEYS: tuple[int, ...] = (
    pygame.K_1,
    pygame.K_2,
    pygame.K_3,
    pygame.K_4,
    pygame.K_5,
    pygame.K_6,
    pygame.K_7,
    pygame.K_8,
    pygame.K_9,
)


class ScreenState(ABC):
    """画面状態ごとのボタン生成・UI 操作・キー入力・前景描画を定義する抽象基底クラス。"""

    name: GameState

    @abstractmethod
    def get_buttons(
        self, engine: SlalomGameEngine, stages: list[StageMetadata]
    ) -> list[UIButtonSpec]:
        """現在の画面状態で表示・操作可能なボタン一覧を返す。

        Args:
            engine: 選択中ステージや状態を参照するゲームエンジン。
            stages: 動的ステージカード生成に用いるステージメタデータ一覧。
        """

    @abstractmethod
    def handle_action(
        self,
        action_id: str,
        engine: SlalomGameEngine,
        hover_ui: HoverUIController,
        now_perf: float,
    ) -> None:
        """クリックまたは 1.0 秒ホバーで決定されたボタンアクションを実行する。

        Args:
            action_id: 発火したボタン識別子（例: "stage:easy", "action:start"）。
            engine: 状態遷移・リセットを実行するゲームエンジン。
            hover_ui: 遷移後にホバー状態をクリアするコントローラ。
            now_perf: プレイ開始時刻およびクールダウン設定に使う現在時刻（秒）。
        """

    @abstractmethod
    def handle_keydown(
        self,
        key: int,
        engine: SlalomGameEngine,
        hover_ui: HoverUIController,
        stages: list[StageMetadata],
        now_perf: float,
    ) -> bool:
        """キー押下イベントを処理する。アプリ終了時は False を返す。

        Args:
            key: Pygame のキーコード（例: pygame.K_r, pygame.K_ESCAPE）。
            engine: 操作対象となるゲームエンジン。
            hover_ui: 遷移時に進捗を初期化するホバー UI コントローラ。
            stages: 数字キー 1〜9 の割り当て先ステージ一覧。
            now_perf: 開始・リセット時刻に使う単調増加タイマー値（秒）。
        """

    @abstractmethod
    def render_foreground(
        self,
        renderer: SlalomRenderer,
        overlay: pygame.Surface,
        engine: SlalomGameEngine,
        fingers: dict[HandSide, FingerState],
        buttons: list[UIButtonSpec],
        hover_progress: dict[str, float],
        mouse_norm: tuple[float, float] | None,
        lead_time: float,
        now_perf: float,
        w: int,
        h: int,
    ) -> None:
        """現在画面の前景 UI およびゲーム要素を透過オーバーレイへ描画する。"""


class MenuState(ScreenState):
    """ステージ選択と開始操作を扱うメニュー画面状態。"""

    name: GameState = "menu"

    def get_buttons(
        self, engine: SlalomGameEngine, stages: list[StageMetadata]
    ) -> list[UIButtonSpec]:
        """動的ステージカード群と START ボタンを生成する。"""
        buttons = build_stage_card_buttons(stages, engine.stage.stage_id)
        buttons.append(
            UIButtonSpec(
                button_id="action:start",
                label="START",
                rect=(0.37, 0.67, 0.26, 0.115),
                accent=COLOR_LEFT_CYAN,
            )
        )
        return buttons

    def handle_action(
        self,
        action_id: str,
        engine: SlalomGameEngine,
        hover_ui: HoverUIController,
        now_perf: float,
    ) -> None:
        """ステージカード選択またはプレイ開始アクションを処理する。"""
        if action_id.startswith("stage:"):
            engine.select_stage(action_id.split(":", 1)[1])
        elif action_id == "action:start":
            engine.start_game(now_perf=now_perf)
            hover_ui.clear(now_perf)

    def handle_keydown(
        self,
        key: int,
        engine: SlalomGameEngine,
        hover_ui: HoverUIController,
        stages: list[StageMetadata],
        now_perf: float,
    ) -> bool:
        """メニュー画面でのショートカット（Q/Esc で終了、Enter/Space で開始、1〜9 で選択）を処理する。"""
        if key in (pygame.K_q, pygame.K_ESCAPE):
            return False
        if key in (pygame.K_RETURN, pygame.K_SPACE):
            self.handle_action("action:start", engine, hover_ui, now_perf)
            return True
        if key in _NUMBER_KEYS:
            idx = _NUMBER_KEYS.index(key)
            if idx < len(stages):
                engine.select_stage(stages[idx].stage_id)
        return True

    def render_foreground(
        self,
        renderer: SlalomRenderer,
        overlay: pygame.Surface,
        engine: SlalomGameEngine,
        fingers: dict[HandSide, FingerState],
        buttons: list[UIButtonSpec],
        hover_progress: dict[str, float],
        mouse_norm: tuple[float, float] | None,
        lead_time: float,
        now_perf: float,
        w: int,
        h: int,
    ) -> None:
        """メニュー UI と指カーソルを描画する。"""
        del lead_time, now_perf
        renderer._draw_menu(overlay, engine, buttons, hover_progress, mouse_norm, w, h)
        renderer._draw_finger_cursors(overlay, engine, fingers, w, h)


class PlayingState(ScreenState):
    """スラロームプレイ中の 2.5D コース描画と中断／リトライ操作を扱う画面状態。"""

    name: GameState = "playing"

    def get_buttons(
        self, engine: SlalomGameEngine, stages: list[StageMetadata]
    ) -> list[UIButtonSpec]:
        """右上のコンパクトな MENU 復帰ボタンを返す。"""
        del engine, stages
        return [
            UIButtonSpec(
                button_id="action:menu",
                label="MENU",
                rect=(0.885, 0.025, 0.095, 0.056),
                accent=COLOR_WHITE,
            )
        ]

    def handle_action(
        self,
        action_id: str,
        engine: SlalomGameEngine,
        hover_ui: HoverUIController,
        now_perf: float,
    ) -> None:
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

    def handle_keydown(
        self,
        key: int,
        engine: SlalomGameEngine,
        hover_ui: HoverUIController,
        stages: list[StageMetadata],
        now_perf: float,
    ) -> bool:
        """プレイ中のキー操作（Q 終了 / Esc メニュー / R リトライ / 1〜9 ステージ切替）を処理する。"""
        if key == pygame.K_q:
            return False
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

    def render_foreground(
        self,
        renderer: SlalomRenderer,
        overlay: pygame.Surface,
        engine: SlalomGameEngine,
        fingers: dict[HandSide, FingerState],
        buttons: list[UIButtonSpec],
        hover_progress: dict[str, float],
        mouse_norm: tuple[float, float] | None,
        lead_time: float,
        now_perf: float,
        w: int,
        h: int,
    ) -> None:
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
            renderer._draw_button(
                overlay, btn, hover_progress.get(btn.button_id, 0.0), mouse_norm, w, h, compact=True
            )


class ResultState(ScreenState):
    """ステージ完了後のリザルト表示と RETRY / MENU 選択を扱う画面状態。"""

    name: GameState = "result"

    def get_buttons(
        self, engine: SlalomGameEngine, stages: list[StageMetadata]
    ) -> list[UIButtonSpec]:
        """リザルト画面の RETRY / MENU ボタン（手を下げすぎず操作しやすい中下段配置）を生成する。"""
        del engine, stages
        return [
            UIButtonSpec(
                button_id="action:retry",
                label="RETRY",
                rect=(0.29, 0.645, 0.19, 0.095),
                accent=COLOR_EMERALD,
            ),
            UIButtonSpec(
                button_id="action:menu",
                label="MENU",
                rect=(0.52, 0.645, 0.19, 0.095),
                accent=COLOR_WHITE,
            ),
        ]

    def handle_action(
        self,
        action_id: str,
        engine: SlalomGameEngine,
        hover_ui: HoverUIController,
        now_perf: float,
    ) -> None:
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

    def handle_keydown(
        self,
        key: int,
        engine: SlalomGameEngine,
        hover_ui: HoverUIController,
        stages: list[StageMetadata],
        now_perf: float,
    ) -> bool:
        """リザルト画面でのキー操作（Q 終了 / Esc メニュー / R リトライ / 1〜9 ステージ切替）を処理する。"""
        if key == pygame.K_q:
            return False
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

    def render_foreground(
        self,
        renderer: SlalomRenderer,
        overlay: pygame.Surface,
        engine: SlalomGameEngine,
        fingers: dict[HandSide, FingerState],
        buttons: list[UIButtonSpec],
        hover_progress: dict[str, float],
        mouse_norm: tuple[float, float] | None,
        lead_time: float,
        now_perf: float,
        w: int,
        h: int,
    ) -> None:
        """リザルトパネルと指カーソルを描画する。"""
        del lead_time, now_perf
        renderer._draw_result_panel(overlay, engine, buttons, hover_progress, mouse_norm, w, h)
        renderer._draw_finger_cursors(overlay, engine, fingers, w, h)


SCREEN_STATES: dict[GameState, ScreenState] = {
    "menu": MenuState(),
    "playing": PlayingState(),
    "result": ResultState(),
}


def get_screen_state(state: GameState) -> ScreenState:
    """GameState 文字列に対応する ScreenState インスタンスを返す。"""
    return SCREEN_STATES[state]


def get_buttons_for_state(
    engine: SlalomGameEngine, stages: list[StageMetadata] | None = None
) -> list[UIButtonSpec]:
    """現在の画面状態に応じたボタン一覧を取得する。"""
    stage_list = stages if stages is not None else engine.list_available_stages()
    return get_screen_state(engine.state).get_buttons(engine, stage_list)


def handle_ui_action(
    action_id: str,
    engine: SlalomGameEngine,
    hover_ui: HoverUIController,
    now_perf: float,
) -> None:
    """現在画面の State オブジェクトへ UI アクション処理を委譲する。"""
    get_screen_state(engine.state).handle_action(action_id, engine, hover_ui, now_perf)
