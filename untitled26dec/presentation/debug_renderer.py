"""F3 デバッグモード用の MediaPipe 21関節骨格・認識情報リアルタイムオーバーレイ描画。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pygame

from untitled26dec.domain.models import (
    COLOR_AMBER,
    COLOR_CRIMSON,
    COLOR_EMERALD,
    COLOR_LEFT_CYAN,
    COLOR_PANEL_BG,
    COLOR_PANEL_BORDER,
    COLOR_RIGHT_MAGENTA,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    COLOR_WHITE,
    FingerState,
    HandDebugInfo,
    HandSide,
)

# MediaPipe HandLandmarker 標準の 21 関節骨格ボーン接続定義
HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),          # 親指
    (0, 5), (5, 6), (6, 7), (7, 8),          # 人差し指
    (5, 9), (9, 10), (10, 11), (11, 12),     # 中指
    (9, 13), (13, 14), (14, 15), (15, 16),   # 薬指
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),  # 小指・手のひら
)


def _draw_hand_skeleton(
    surf: pygame.Surface,
    hand: HandDebugInfo,
    font_factory: Callable[[int, bool], pygame.font.Font],
    w: int,
    h: int,
) -> None:
    """片手ぶんの 21 関節骨格・人差し指強調・EMA 補正ベクトル・ラベルを描画する。

    Args:
        surf: 描画先の透過オーバーレイ Surface。
        hand: MediaPipe から取得した片手のデバッグ認識情報。
        font_factory: サイズ・太字指定でフォントを返す生成関数。
        w: 描画領域の幅（ピクセル）。
        h: 描画領域の高さ（ピクセル）。
    """
    side_col = COLOR_LEFT_CYAN if hand.side == "left" else COLOR_RIGHT_MAGENTA
    state_col = COLOR_EMERALD if hand.active else COLOR_CRIMSON
    pts = [(int(x * w), int(y * h)) for x, y in hand.landmarks]

    # 21関節間の骨格ボーン線を描画
    for i, j in HAND_CONNECTIONS:
        if i < len(pts) and j < len(pts):
            is_index = (i, j) in ((5, 6), (6, 7), (7, 8))
            col = state_col if is_index else side_col
            pygame.draw.line(surf, (*col, 215 if is_index else 155), pts[i], pts[j], 3 if is_index else 2)

    # 各関節点と人差し指 PIP(#6)・TIP(#8) の強調マーカーを描画
    for idx, pos in enumerate(pts):
        if idx == 8:
            pygame.draw.circle(surf, (*state_col, 245), pos, 7)
            pygame.draw.circle(surf, (*COLOR_WHITE, 250), pos, 7, 2)
        elif idx == 6:
            pygame.draw.circle(surf, (*COLOR_AMBER, 235), pos, 5)
        else:
            pygame.draw.circle(surf, (*side_col, 210), pos, 3)

    # 生座標 (raw_tip) と平滑化後座標 (smoothed_tip) の差を可視化
    raw_px = (int(hand.raw_tip[0] * w), int(hand.raw_tip[1] * h))
    smooth_px = (int(hand.smoothed_tip[0] * w), int(hand.smoothed_tip[1] * h))
    pygame.draw.line(surf, (*COLOR_WHITE, 210), raw_px, smooth_px, 2)

    if pts:
        lbl = f"{hand.side.upper()} [raw:{hand.raw_label}] {'ACTIVE' if hand.active else 'FIST'}"
        txt = font_factory(12, True).render(lbl, True, state_col)
        wx, wy = pts[0]
        box = txt.get_rect(midtop=(wx, min(h - 22, wy + 10))).inflate(10, 4)
        pygame.draw.rect(surf, (*COLOR_PANEL_BG, 210), box, border_radius=5)
        surf.blit(txt, txt.get_rect(center=box.center))


def _format_hand_line(
    side: HandSide, finger: FingerState, debug_by_side: dict[HandSide, HandDebugInfo]
) -> tuple[str, tuple[int, int, int]]:
    """HUD パネル用の片手ステータス文字列と表示色を組み立てる。

    Args:
        side: 対象の手（"left" または "right"）。
        finger: 平滑化後の現在の指トラッキング状態。
        debug_by_side: 左右別の HandDebugInfo マッピング辞書。
    """
    prefix = "L" if side == "left" else "R"
    if not finger.detected:
        return f"{prefix}: NONE", COLOR_TEXT_SECONDARY
    state_txt = "ACTIVE" if finger.active else "FIST"
    col = COLOR_EMERALD if finger.active else COLOR_CRIMSON
    raw_lbl = debug_by_side[side].raw_label if side in debug_by_side else "?"
    return f"{prefix}: {state_txt:6s} ({finger.x:.2f}, {finger.y:.2f}) [raw:{raw_lbl}]", col


def _draw_debug_hud(
    surf: pygame.Surface,
    debug_info: dict[str, Any],
    fingers: dict[HandSide, FingerState],
    font_factory: Callable[[int, bool], pygame.font.Font],
) -> None:
    """画面左上に MediaPipe バックエンド・推論時間・左右検出状態の HUD パネルを描画する。

    Args:
        surf: 描画先の透過オーバーレイ Surface。
        debug_info: HandTracker.get_debug_snapshot() が返す辞書データ。
        fingers: 現在の左右 FingerState 辞書。
        font_factory: サイズ・太字指定でフォントを返す生成関数。
    """
    hands: list[HandDebugInfo] = debug_info.get("hands", [])
    debug_by_side = {h.side: h for h in hands}
    iw, ih = debug_info.get("infer_size", (0, 0))
    infer_ms = float(debug_info.get("infer_ms", 0.0))
    backend = str(debug_info.get("backend", "unknown"))

    l_txt, l_col = _format_hand_line("left", fingers["left"], debug_by_side)
    r_txt, r_col = _format_hand_line("right", fingers["right"], debug_by_side)
    rows = [
        (f"DEBUG [F3]  MediaPipe:{backend}  {iw}x{ih}  {infer_ms:.1f}ms", COLOR_TEXT_PRIMARY, True),
        (f"HANDS: {len(hands)}/2   (TIP=#8 vs PIP=#6 -> ACTIVE / FIST)", COLOR_TEXT_SECONDARY, False),
        (l_txt, l_col, False),
        (r_txt, r_col, False),
    ]

    panel = pygame.Rect(14, 54, 380, 18 + len(rows) * 19)
    pygame.draw.rect(surf, (*COLOR_PANEL_BG, 212), panel, border_radius=8)
    pygame.draw.rect(surf, (*COLOR_PANEL_BORDER, 200), panel, width=1, border_radius=8)
    for idx, (text, color, bold) in enumerate(rows):
        rendered = font_factory(12, bold).render(text, True, color)
        surf.blit(rendered, (panel.left + 10, panel.top + 8 + idx * 19))


def draw_mediapipe_debug_overlay(
    surf: pygame.Surface,
    debug_info: dict[str, Any],
    fingers: dict[HandSide, FingerState],
    font_factory: Callable[[int, bool], pygame.font.Font],
    w: int,
    h: int,
) -> None:
    """F3 デバッグモード有効時に 21 関節骨格と MediaPipe 認識状態 HUD を重ね描きする。

    Args:
        surf: 描画先の透過オーバーレイ Surface。
        debug_info: HandTracker.get_debug_snapshot() が返す辞書データ。
        fingers: 現在の左右 FingerState 辞書。
        font_factory: サイズ・太字指定でフォントを返す生成関数。
        w: 画面幅（ピクセル）。
        h: 画面高さ（ピクセル）。
    """
    for hand in debug_info.get("hands", []):
        _draw_hand_skeleton(surf, hand, font_factory, w, h)
    _draw_debug_hud(surf, debug_info, fingers, font_factory)
