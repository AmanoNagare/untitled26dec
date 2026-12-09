"""pygame-ce によるカメラ背景・2.5D コース・UI・デバッグオーバーレイ統合レンダラー。"""

from __future__ import annotations

from typing import Any

import numpy as np
import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.models import (
    COLOR_BG_DARK,
    MIN_LEAD_TIME_SEC,
    FingerState,
    HandSide,
    UIButtonSpec,
)
from untitled26dec.presentation.course_renderer import CourseRenderMixin
from untitled26dec.presentation.debug_renderer import draw_mediapipe_debug_overlay
from untitled26dec.presentation.states import get_buttons_for_state, get_screen_state
from untitled26dec.presentation.ui_renderer import UIRenderMixin
from untitled26dec.presentation.widgets import draw_difficulty_dots, draw_minimal_button


class SlalomRenderer(CourseRenderMixin, UIRenderMixin):
    """単一 SRCALPHA オーバーレイ合成と State 委譲で 60fps 描画を行うメインレンダラー。"""

    def __init__(self) -> None:
        """レイヤーキャッシュとシステムフォント設定を初期化する。"""
        self._overlay_size: tuple[int, int] = (0, 0)
        self._overlay: pygame.Surface | None = None
        self._veil: pygame.Surface | None = None
        self._fonts: dict[tuple[int, bool], pygame.font.Font] = {}
        self._text_cache: dict[tuple[int, bool, str, tuple[int, int, int]], pygame.Surface] = {}
        self._font_family = self._resolve_font_family()

    @staticmethod
    def _resolve_font_family() -> str | None:
        """OS にインストール済みの読みやすいサンセリフ系フォント名を検索する。"""
        for name in ("segoeui", "arial", "helvetica", "dejavusans"):
            if pygame.font.match_font(name):
                return name
        return None

    def _font(self, size: int, bold: bool = False) -> pygame.font.Font:
        """指定サイズ・太字のフォントオブジェクトをキャッシュ付きで返す。

        Args:
            size: フォントサイズ（ピクセル、最小 10px にクランプ）。
            bold: 太字フォントを使用する場合は True。
        """
        size = max(10, size)
        key = (size, bold)
        cached = self._fonts.get(key)
        if cached is not None:
            return cached
        font = (
            pygame.font.SysFont(self._font_family, size, bold=bold)
            if self._font_family is not None
            else pygame.font.Font(None, size)
        )
        self._fonts[key] = font
        return font

    def _render_text(
        self, size: int, bold: bool, text: str, color: tuple[int, int, int]
    ) -> pygame.Surface:
        """テキスト Surface を有界キャッシュ（最大 128 件）付きで生成・再利用する。

        Args:
            size: フォントサイズ（ピクセル）。
            bold: 太字にする場合は True。
            text: 描画する文字列。
            color: 文字色の RGB タプル。
        """
        key = (max(10, size), bold, text, color)
        cached = self._text_cache.get(key)
        if cached is not None:
            return cached
        if len(self._text_cache) >= 128:
            self._text_cache.clear()
        surf = self._font(size, bold=bold).render(text, True, color)
        self._text_cache[key] = surf
        return surf

    def _ensure_layers(self, w: int, h: int) -> tuple[pygame.Surface, pygame.Surface]:
        """画面サイズ変更時のみ透過オーバーレイと暗幕ベールを再確保する。

        Args:
            w: 画面幅（ピクセル）。
            h: 画面高さ（ピクセル）。
        """
        if self._overlay is None or self._veil is None or self._overlay_size != (w, h):
            self._overlay = pygame.Surface((w, h), pygame.SRCALPHA)
            self._veil = pygame.Surface((w, h), pygame.SRCALPHA)
            self._veil.fill((*COLOR_BG_DARK, 152))
            self._overlay_size = (w, h)
        return self._overlay, self._veil

    def _blit_camera_background(
        self, screen: pygame.Surface, camera_rgb: np.ndarray | None, veil: pygame.Surface, w: int, h: int
    ) -> None:
        """カメラ RGB 画像を画面サイズへ描画し、視認性確保用の暗幕ベールを重ねる。

        Args:
            screen: 描画先メインディスプレイ Surface。
            camera_rgb: 鏡像・クロップ済みのカメラ背景 RGB 配列（未取得時は None）。
            veil: カメラ映像の上に重ねる半透明ダークベール Surface。
            w: 画面幅（ピクセル）。
            h: 画面高さ（ピクセル）。
        """
        if camera_rgb is not None and camera_rgb.size > 0:
            ch, cw = camera_rgb.shape[:2]
            cam_surf = pygame.image.frombuffer(camera_rgb, (cw, ch), "RGB")
            if (cw, ch) != (w, h):
                cam_surf = pygame.transform.scale(cam_surf, (w, h))
            screen.blit(cam_surf, (0, 0))
            screen.blit(veil, (0, 0))
        else:
            screen.fill(COLOR_BG_DARK)

    def render(
        self,
        screen: pygame.Surface,
        camera_rgb: np.ndarray | None,
        engine: SlalomGameEngine,
        fingers: dict[HandSide, FingerState],
        now_perf: float,
        buttons: list[UIButtonSpec] | None = None,
        hover_progress: dict[str, float] | None = None,
        mouse_norm: tuple[float, float] | None = None,
        fps: float = 0.0,
        debug_mode: bool = False,
        debug_info: dict[str, Any] | None = None,
    ) -> None:
        """カメラ背景・現在画面状態・F3 デバッグオーバーレイを1フレームぶん合成描画する。

        Args:
            screen: 描画先メインディスプレイ Surface。
            camera_rgb: 鏡像・クロップ済みのカメラ背景 RGB 配列（未取得時は None）。
            engine: 現在の進行・ノーツ・エフェクトを保持するゲームエンジン。
            fingers: 左右それぞれの現在の FingerState 辞書。
            now_perf: 単調増加の現在時刻（秒）。
            buttons: 現在画面の操作ボタン定義一覧（省略時は状態から自動生成）。
            hover_progress: ボタン ID ごとの指ホバー進捗率 (0.0〜1.0)。
            mouse_norm: マウスカーソルの正規化座標 (x, y)、ウィンドウ外は None。
            fps: 右下に表示する現在フレームレート。
            debug_mode: F3 キーで切り替えられる MediaPipe デバッグ表示の有効フラグ。
            debug_info: HandTracker.get_debug_snapshot() が返す認識詳細辞書。
        """
        w, h = screen.get_size()
        overlay, veil = self._ensure_layers(w, h)
        overlay.fill((0, 0, 0, 0))
        self._blit_camera_background(screen, camera_rgb, veil, w, h)

        btns = buttons if buttons is not None else get_buttons_for_state(engine)
        lead_time = max(MIN_LEAD_TIME_SEC, engine.stage.lead_time_sec)
        get_screen_state(engine.state).render_foreground(
            self, overlay, engine, fingers, btns, hover_progress or {}, mouse_norm, lead_time, now_perf, w, h
        )
        if debug_mode:
            draw_mediapipe_debug_overlay(overlay, debug_info or {}, fingers, self._font, w, h)

        self._draw_fps_badge(overlay, fps, w, h)
        screen.blit(overlay, (0, 0))

    def _draw_button(
        self,
        surf: pygame.Surface,
        btn: UIButtonSpec,
        progress: float,
        mouse_norm: tuple[float, float] | None,
        w: int,
        h: int,
        compact: bool,
    ) -> None:
        """共通ミニマルボタン描画ヘルパーへ委譲する。

        Args:
            surf: 描画先の透過オーバーレイ Surface。
            btn: 描画するボタン仕様。
            progress: 指ホバー充填率 (0.0〜1.0)。
            mouse_norm: マウスの正規化座標（未フォーカス時は None）。
            w: 画面幅（ピクセル）。
            h: 画面高さ（ピクセル）。
            compact: プレイ中右上用の小型スタイルにする場合は True。
        """
        draw_minimal_button(surf, btn, progress, mouse_norm, self._font, w, h, compact=compact)

    def _draw_difficulty_dots(
        self, surf: pygame.Surface, engine: SlalomGameEngine, start_x: int, center_y: int
    ) -> None:
        """選択中ステージの難易度ドット（またはカスタムアクセント点）を描画する。

        Args:
            surf: 描画先の透過オーバーレイ Surface。
            engine: 現在選択中ステージ情報を保持するゲームエンジン。
            start_x: 左端ドットの中心 X 座標（ピクセル）。
            center_y: ドット列の中心 Y 座標（ピクセル）。
        """
        draw_difficulty_dots(
            surf,
            engine.stage.stage_id,
            start_x,
            center_y,
            accent_color=engine.stage.accent_color,
            difficulty_level=engine.stage.difficulty_level,
        )
