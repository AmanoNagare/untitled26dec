"""MENU / PLAYING / RESULT 画面状態パッケージおよびディスパッチ関数。"""

from __future__ import annotations

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import GameState
from untitled26dec.domain.models import StageMetadata, UIButtonSpec
from untitled26dec.presentation.states.menu_state import MenuState
from untitled26dec.presentation.states.playing_state import PlayingState
from untitled26dec.presentation.states.result_state import ResultState
from untitled26dec.presentation.states.screen_state import ScreenState
from untitled26dec.presentation.widgets import HoverUIController

SCREEN_STATES: dict[GameState, ScreenState] = {
    "menu": MenuState(),
    "playing": PlayingState(),
    "result": ResultState(),
}


def get_screen_state(state: GameState) -> ScreenState:
    """GameState 文字列に対応する ScreenState インスタンスを返す。"""
    return SCREEN_STATES[state]


def get_buttons_for_state(engine: SlalomGameEngine, stages: list[StageMetadata] | None = None) -> list[UIButtonSpec]:
    """現在の画面状態に応じたボタン一覧を取得する。"""
    stage_list = stages if stages is not None else engine.list_available_stages()
    return get_screen_state(engine.state).get_buttons(engine, stage_list)


def handle_ui_action(action_id: str, engine: SlalomGameEngine, hover_ui: HoverUIController, now_perf: float) -> None:
    """現在画面の State オブジェクトへ UI アクション処理を委譲する。"""
    get_screen_state(engine.state).handle_action(action_id, engine, hover_ui, now_perf)


__all__ = [
    "ScreenState", "MenuState", "PlayingState", "ResultState",
    "SCREEN_STATES", "get_screen_state", "get_buttons_for_state", "handle_ui_action",
]
