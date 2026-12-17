"""指カーソル・上部進行タイムライン・FPS バッジ・判定色変換ヘルパー。"""

from __future__ import annotations

from collections.abc import Callable

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import (
    COLOR_AMBER, COLOR_CRIMSON, COLOR_DIM, COLOR_EMERALD,
    COLOR_LEFT_CYAN, COLOR_RIGHT_MAGENTA, COLOR_TEXT_MUTED, COLOR_WHITE, HandSide, JudgeKind,
)
from untitled26dec.domain.math_utils import clamp
from untitled26dec.domain.models import FingerState, GateSideRuntime

TextRenderer = Callable[[int, bool, str, tuple[int, int, int]], pygame.Surface]


def judge_color(judge: JudgeKind) -> tuple[int, int, int]:
    """判定種別に対応するノンバーバル表現色（緑／オレンジ／赤／グレー）を返す。"""
    if judge == "clean": return COLOR_EMERALD
    if judge == "near": return COLOR_AMBER
    if judge == "miss": return COLOR_CRIMSON
    return COLOR_DIM


def draw_finger_cursors(surf: pygame.Surface, engine: SlalomGameEngine, fingers: dict[HandSide, FingerState], w: int, h: int) -> None:
    """左右の人差し指カーソルと直近8フレームの移動軌跡を描画する。"""
    for side, color in (("left", COLOR_LEFT_CYAN), ("right", COLOR_RIGHT_MAGENTA)):
        trail = list(engine.trails[side])
        if len(trail) >= 2:
            n = len(trail)
            for idx in range(1, n):
                ratio = idx / n
                p1 = (int(trail[idx - 1][0] * w), int(trail[idx - 1][1] * h))
                p2 = (int(trail[idx][0] * w), int(trail[idx][1] * h))
                pygame.draw.line(surf, (*color, int(125 * ratio)), p1, p2, max(1, int(5 * ratio)))

        finger = fingers[side]
        if not finger.detected: continue
        cx, cy = int(finger.x * w), int(finger.y * h)
        if finger.active:
            pygame.draw.circle(surf, (*color, 55), (cx, cy), 25)
            pygame.draw.circle(surf, (*color, 130), (cx, cy), 19, 3)
            pygame.draw.circle(surf, (*color, 245), (cx, cy), 15, 2)
            pygame.draw.circle(surf, (*COLOR_WHITE, 250), (cx, cy), 5)
        else: pygame.draw.circle(surf, (*color, 64), (cx, cy), 10, 1)


def draw_top_timeline(surf: pygame.Surface, engine: SlalomGameEngine, w: int) -> None:
    """画面上部にステージ進行バーと確定済み判定ドット／トンネル帯を描画する。"""
    margin_x = int(w * 0.12)
    bar_w = max(1, w - 2 * margin_x)
    bar_y, bar_h = 18, 4
    dur = max(engine.stage.duration_sec, 1e-4)

    pygame.draw.rect(surf, (70, 78, 96, 160), pygame.Rect(margin_x, bar_y, bar_w, bar_h), border_radius=2)
    fill_w = max(0, int(bar_w * clamp(engine.elapsed / dur, 0.0, 1.0)))
    if fill_w > 0: pygame.draw.rect(surf, (*COLOR_WHITE, 230), pygame.Rect(margin_x, bar_y, fill_w, bar_h), border_radius=2)

    for gate_rt in engine.gates:
        gx = margin_x + int(bar_w * (gate_rt.spec.time_sec / dur))
        for offset_y, side in ((-6, "left"), (bar_h + 6, "right")):
            side_rt: GateSideRuntime | None = getattr(gate_rt, side)
            if side_rt is not None and side_rt.judge != "pending":
                col = (*judge_color(side_rt.judge), 235)
                pygame.draw.circle(surf, col, (gx, bar_y + offset_y), 3)

    for tun_rt in engine.tunnels:
        if tun_rt.judge == "pending": continue
        x1 = margin_x + int(bar_w * (tun_rt.spec.start_time / dur))
        x2 = margin_x + int(bar_w * (tun_rt.spec.end_time / dur))
        ty = bar_y - 8 if tun_rt.spec.side == "left" else bar_y + bar_h + 4
        rect = pygame.Rect(x1, ty, max(4, x2 - x1), 4)
        pygame.draw.rect(surf, (*judge_color(tun_rt.judge), 235), rect, border_radius=2)


def draw_fps_badge(surf: pygame.Surface, render_text: TextRenderer, fps: float, w: int, h: int) -> None:
    """画面右下に控えめなフレームレート表示をキャッシュ済みテキストで描画する。"""
    if fps <= 0.0: return
    txt = render_text(13, False, f"{int(round(fps)):02d} FPS", COLOR_TEXT_MUTED)
    txt.set_alpha(155)
    surf.blit(txt, (w - txt.get_width() - 14, h - txt.get_height() - 10))
