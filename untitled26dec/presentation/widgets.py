"""指ホバー選択コントローラ・動的ステージカード配置・ミニマル UI 描画部品。"""

from __future__ import annotations

from collections.abc import Callable

import pygame

from untitled26dec.domain.models import (
    COLOR_AMBER,
    COLOR_CRIMSON,
    COLOR_DIM,
    COLOR_EMERALD,
    COLOR_PANEL_BG,
    COLOR_PANEL_BG_HOVER,
    COLOR_PANEL_BORDER,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    STAGE_ORDER,
    FingerState,
    HandSide,
    StageMetadata,
    UIButtonSpec,
    clamp,
)


class HoverUIController:
    """立てた人差し指の 1.0 秒ホバー決定とマウスクリック判定を管理する UI コントローラ。"""

    HOVER_DURATION_SEC = 1.0
    COOLDOWN_SEC = 0.45

    def __init__(self) -> None:
        self.progress: dict[str, float] = {}
        self._cooldown_until: float = 0.0
        self._last_update: float | None = None

    def clear(self, now_perf: float | None = None) -> None:
        """全ボタンのホバー進捗をリセットし、誤連続入力を防ぐクールダウンを設定する。

        Args:
            now_perf: クールダウン終了時刻の基準となる単調増加タイマー値（省略時は即時解除）。
        """
        self.progress.clear()
        if now_perf is not None:
            self._cooldown_until = now_perf + self.COOLDOWN_SEC
            self._last_update = now_perf

    @staticmethod
    def _contains(rect: tuple[float, float, float, float], x: float, y: float) -> bool:
        """正規化座標 (x, y) が矩形 (rx, ry, rw, rh) の内側にあるか判定する。"""
        rx, ry, rw, rh = rect
        return rx <= x <= rx + rw and ry <= y <= ry + rh

    def hit_test(
        self, buttons: list[UIButtonSpec], norm_x: float, norm_y: float
    ) -> str | None:
        """指定した正規化座標に重なるボタン ID を返す（該当なしなら None）。

        Args:
            buttons: 判定対象となるボタン仕様リスト。
            norm_x: 画面幅で正規化した X 座標 (0.0〜1.0)。
            norm_y: 画面高さで正規化した Y 座標 (0.0〜1.0)。
        """
        for btn in buttons:
            if self._contains(btn.rect, norm_x, norm_y):
                return btn.button_id
        return None

    def update_hover(
        self,
        buttons: list[UIButtonSpec],
        fingers: dict[HandSide, FingerState],
        now_perf: float,
    ) -> str | None:
        """各ボタンのホバーゲージを増減し、1.0 秒満了したボタン ID があれば返す。

        Args:
            buttons: 現在画面に表示中のボタン仕様リスト。
            fingers: 左右それぞれの現在 FingerState 辞書（active=True の指のみ反応）。
            now_perf: フレーム経過時間の算出に使う単調増加タイマー値（秒）。
        """
        dt = 0.0 if self._last_update is None else clamp(now_perf - self._last_update, 0.0, 0.1)
        self._last_update = now_perf

        active_ids = {b.button_id for b in buttons}
        for stale_id in [bid for bid in self.progress if bid not in active_ids]:
            del self.progress[stale_id]

        if now_perf < self._cooldown_until:
            for bid in active_ids:
                self.progress[bid] = 0.0
            return None

        triggered: str | None = None
        for btn in buttons:
            hovered = any(
                fingers[s].detected and fingers[s].active and self._contains(btn.rect, fingers[s].x, fingers[s].y)
                for s in ("left", "right")
            )
            cur = self.progress.get(btn.button_id, 0.0)
            if hovered:
                cur = min(1.0, cur + dt / self.HOVER_DURATION_SEC)
                if cur >= 1.0 and triggered is None:
                    triggered = btn.button_id
            else:
                cur = max(0.0, cur - dt * 2.5)
            self.progress[btn.button_id] = cur

        if triggered is not None:
            self.clear(now_perf)
        return triggered


def _stage_card_grid_metrics(count: int) -> tuple[int, float, float, float, float, float]:
    """ステージ件数に応じたグリッド配置パラメータ (cols, w, h, gap_x, gap_y, top) を返す。"""
    if count <= 3:
        return count, 0.20, 0.21, 0.032, 0.0, 0.37
    if count <= 6:
        return 3, 0.20, 0.145, 0.030, 0.025, 0.315
    return 4, 0.18, 0.13, 0.022, 0.022, 0.30


def build_stage_card_buttons(
    stages: list[StageMetadata], selected_stage_id: str
) -> list[UIButtonSpec]:
    """任意件数のステージメタデータを中央揃えグリッドの UIButtonSpec 一覧へ変換する。

    Args:
        stages: メニューに表示するステージメタデータ一覧（表示順ソート済み）。
        selected_stage_id: 現在選択中として強調表示するステージ ID。
    """
    count = len(stages)
    if count == 0:
        return []

    cols, card_w, card_h, gap_x, gap_y, area_top = _stage_card_grid_metrics(count)
    rows = [stages[i : i + cols] for i in range(0, count, cols)]
    buttons: list[UIButtonSpec] = []

    for row_idx, row in enumerate(rows):
        total_w = len(row) * card_w + max(0, len(row) - 1) * gap_x
        start_x = (1.0 - total_w) * 0.5
        y = area_top + row_idx * (card_h + gap_y)
        for col_idx, meta in enumerate(row):
            buttons.append(
                UIButtonSpec(
                    button_id=f"stage:{meta.stage_id}",
                    label=meta.title,
                    subtitle=meta.subtitle,
                    rect=(start_x + col_idx * (card_w + gap_x), y, card_w, card_h),
                    accent=meta.accent_color,
                    selected=(meta.stage_id == selected_stage_id),
                    difficulty_level=meta.difficulty_level,
                )
            )
    return buttons


def draw_difficulty_dots(
    surf: pygame.Surface,
    stage_id: str,
    start_x: int,
    center_y: int,
    accent_color: tuple[int, int, int] | None = None,
    difficulty_level: int | None = None,
) -> None:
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
        if idx < level:
            pygame.draw.circle(surf, (*active_color, 240), (cx, center_y), 4)
        else:
            pygame.draw.circle(surf, (*COLOR_DIM, 160), (cx, center_y), 4, 1)


def draw_stage_card(
    surf: pygame.Surface,
    btn: UIButtonSpec,
    progress: float,
    mouse_norm: tuple[float, float] | None,
    font_factory: Callable[[int, bool], pygame.font.Font],
    w: int,
    h: int,
) -> None:
    """メニュー画面のステージ選択カード（選択枠・ホバー進捗バー・タイトル）を描画する。"""
    rx, ry, rw, rh = btn.rect
    rect = pygame.Rect(int(rx * w), int(ry * h), int(rw * w), int(rh * h))
    mouse_over = mouse_norm is not None and HoverUIController._contains(btn.rect, mouse_norm[0], mouse_norm[1])

    highlighted = btn.selected or progress > 0.01
    bg = COLOR_PANEL_BG_HOVER if (mouse_over or highlighted) else COLOR_PANEL_BG
    pygame.draw.rect(surf, (*bg, 225 if highlighted else 195), rect, border_radius=12)

    border_col = btn.accent if highlighted else COLOR_PANEL_BORDER
    pygame.draw.rect(surf, (*border_col, 230 if btn.selected else 165), rect, width=2 if highlighted else 1, border_radius=12)

    if progress > 0.005:
        bar_rect = pygame.Rect(rect.left + 8, rect.bottom - 11, int((rect.width - 16) * progress), 5)
        pygame.draw.rect(surf, (*btn.accent, 235), bar_rect, border_radius=3)

    dot_y = rect.top + int(rect.height * 0.24)
    if btn.difficulty_level > 0:
        for idx in range(3):
            cx = rect.centerx - 16 + idx * 16
            if idx < btn.difficulty_level:
                pygame.draw.circle(surf, (*btn.accent, 240), (cx, dot_y), 4)
            else:
                pygame.draw.circle(surf, (*COLOR_DIM, 140), (cx, dot_y), 4, 1)
    else:
        pygame.draw.circle(surf, (*btn.accent, 235), (rect.centerx, dot_y), 4)

    title_font = font_factory(max(14, min(int(h * 0.032), int(rect.height * 0.24))), True)
    sub_font = font_factory(max(10, min(int(h * 0.016), int(rect.height * 0.13))), False)
    title_s = title_font.render(btn.label, True, COLOR_TEXT_PRIMARY)
    sub_s = sub_font.render(btn.subtitle, True, COLOR_TEXT_SECONDARY)
    surf.blit(title_s, title_s.get_rect(center=(rect.centerx, rect.top + int(rect.height * 0.54))))
    surf.blit(sub_s, sub_s.get_rect(center=(rect.centerx, rect.top + int(rect.height * 0.77))))


def draw_minimal_button(
    surf: pygame.Surface,
    btn: UIButtonSpec,
    progress: float,
    mouse_norm: tuple[float, float] | None,
    font_factory: Callable[[int, bool], pygame.font.Font],
    w: int,
    h: int,
    compact: bool,
) -> None:
    """ホバー充填ゲージ付きのミニマル操作ボタン（START / RETRY / MENU）を描画する。"""
    rx, ry, rw, rh = btn.rect
    rect = pygame.Rect(int(rx * w), int(ry * h), int(rw * w), int(rh * h))
    mouse_over = mouse_norm is not None and HoverUIController._contains(btn.rect, mouse_norm[0], mouse_norm[1])
    radius = 8 if compact else 12
    active_hover = mouse_over or progress > 0.01

    bg = COLOR_PANEL_BG_HOVER if active_hover else COLOR_PANEL_BG
    pygame.draw.rect(surf, (*bg, 175 if compact else 210), rect, border_radius=radius)

    if progress > 0.005:
        pygame.draw.rect(surf, (*btn.accent, 82), pygame.Rect(rect.left, rect.top, max(4, int(rect.width * progress)), rect.height), border_radius=radius)
        bar_h = 3 if compact else 4
        pygame.draw.rect(
            surf,
            (*btn.accent, 240),
            pygame.Rect(rect.left + 6, rect.bottom - bar_h - 3, max(2, int((rect.width - 12) * progress)), bar_h),
            border_radius=2,
        )

    border_col = btn.accent if active_hover else COLOR_PANEL_BORDER
    pygame.draw.rect(surf, (*border_col, 220), rect, width=2 if active_hover else 1, border_radius=radius)

    label_font = font_factory(max(12, int(h * 0.019)) if compact else max(18, int(h * 0.032)), True)
    label_s = label_font.render(btn.label, True, COLOR_TEXT_PRIMARY)
    surf.blit(label_s, label_s.get_rect(center=rect.center))
