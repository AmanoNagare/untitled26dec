"""画面状態ごとの振る舞いを定義する抽象 ScreenState 基底クラス。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import GameState, HandSide
from untitled26dec.domain.models import FingerState, StageMetadata, UIButtonSpec
from untitled26dec.presentation.widgets import HoverUIController

if TYPE_CHECKING: from untitled26dec.presentation.renderer import SlalomRenderer

_NUMBER_KEYS: tuple[int, ...] = (
    pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
    pygame.K_6, pygame.K_7, pygame.K_8, pygame.K_9,
)


class ScreenState(ABC):
    """画面状態ごとのボタン生成・UI 操作・キー入力・前景描画を定義する抽象基底クラス。"""

    name: GameState

    @abstractmethod
    def get_buttons(self, engine: SlalomGameEngine, stages: list[StageMetadata]) -> list[UIButtonSpec]:
        """現在の画面状態で表示・操作可能なボタン一覧を返す。"""

    @abstractmethod
    def handle_action(self, action_id: str, engine: SlalomGameEngine, hover_ui: HoverUIController, now_perf: float) -> None:
        """クリックまたは 1.0 秒ホバーで決定されたボタンアクションを実行する。"""

    @abstractmethod
    def handle_keydown(self, key: int, engine: SlalomGameEngine, hover_ui: HoverUIController, stages: list[StageMetadata], now_perf: float) -> bool:
        """キー押下イベントを処理する。アプリ終了時は False を返す。"""

    @abstractmethod
    def render_foreground(self, renderer: SlalomRenderer, overlay: pygame.Surface, engine: SlalomGameEngine, fingers: dict[HandSide, FingerState], buttons: list[UIButtonSpec], hover_progress: dict[str, float], mouse_norm: tuple[float, float] | None, lead_time: float, now_perf: float, w: int, h: int) -> None:
        """現在画面の前景 UI およびゲーム要素を透過オーバーレイへ描画する。"""
