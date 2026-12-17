"""リザルト画面（判定円グラフ・左右タイムライン・コース軌跡マップ・パネル全体）描画ヘルパー。"""

from __future__ import annotations

import math
from collections.abc import Callable

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import (
    COLOR_AMBER, COLOR_CRIMSON, COLOR_EMERALD, COLOR_LEFT_CYAN, COLOR_PANEL_BG,
    COLOR_PANEL_BORDER, COLOR_RIGHT_MAGENTA, COLOR_TEXT_SECONDARY, JudgeKind,
)
from untitled26dec.domain.models import GateSideRuntime, GateSideSpec, UIButtonSpec
from untitled26dec.presentation.ui.hud_drawer import judge_color
from untitled26dec.presentation.widgets import draw_difficulty_dots, draw_minimal_button

FontFactory = Callable[[int, bool], pygame.font.Font]


def count_judgements(engine: SlalomGameEngine) -> dict[str, int]:
    """全ゲート・トンネルの clean / near / miss 件数を集計する。"""
    counts = {"clean": 0, "near": 0, "miss": 0}
    for gate_rt in engine.gates:
        for side in ("left", "right"):
            side_rt: GateSideRuntime | None = getattr(gate_rt, side)
            if side_rt is not None and side_rt.judge in counts: counts[side_rt.judge] += 1
    for tun_rt in engine.tunnels:
        if tun_rt.judge in counts: counts[tun_rt.judge] += 1
    return counts


def draw_result_ring(surf: pygame.Surface, panel: pygame.Rect, engine: SlalomGameEngine, h: int) -> None:
    """リザルト右上に判定比率を示すノンバーバル円グラフを描画する。"""
    counts = count_judgements(engine)
    total = max(1, sum(counts.values()))
    ring_r = max(16, int(h * 0.028))
    ring_rect = pygame.Rect(panel.right - 36 - ring_r * 2, panel.top + 14, ring_r * 2, ring_r * 2)
    angle_cur = math.pi * 0.5
    for kind, color in (("clean", COLOR_EMERALD), ("near", COLOR_AMBER), ("miss", COLOR_CRIMSON)):
        frac = counts[kind] / total
        if frac > 0.002:
            sweep = 2.0 * math.pi * frac
            pygame.draw.arc(surf, (*color, 245), ring_rect, angle_cur - sweep, angle_cur, 5)
            angle_cur -= sweep


def draw_result_timeline(surf: pygame.Surface, panel: pygame.Rect, engine: SlalomGameEngine) -> int:
    """リザルト上段の左右別タイムライン結果バーを描画し、下端 Y 座標を返す。"""
    bar_left, bar_right = panel.left + 58, panel.right - 36
    bar_area_w = max(1, bar_right - bar_left)
    bar_h = max(14, int(panel.height * 0.044))
    left_y = panel.top + int(panel.height * 0.135)
    right_y = left_y + bar_h + 8
    dur = max(engine.stage.duration_sec, 1e-4)

    pygame.draw.circle(surf, (*COLOR_LEFT_CYAN, 240), (panel.left + 34, left_y + bar_h // 2), 6)
    pygame.draw.circle(surf, (*COLOR_RIGHT_MAGENTA, 240), (panel.left + 34, right_y + bar_h // 2), 6)
    pygame.draw.rect(surf, (30, 36, 50, 200), pygame.Rect(bar_left, left_y, bar_area_w, bar_h), border_radius=4)
    pygame.draw.rect(surf, (30, 36, 50, 200), pygame.Rect(bar_left, right_y, bar_area_w, bar_h), border_radius=4)

    for gate_rt in engine.gates:
        gx = bar_left + int((gate_rt.spec.time_sec / dur) * bar_area_w)
        for y_row, side in ((left_y, "left"), (right_y, "right")):
            side_rt = getattr(gate_rt, side)
            if side_rt is not None:
                rect = pygame.Rect(gx - 4, y_row + 2, 9, bar_h - 4)
                pygame.draw.rect(surf, (*judge_color(side_rt.judge), 240), rect, border_radius=3)

    for tun_rt in engine.tunnels:
        x1 = bar_left + int((tun_rt.spec.start_time / dur) * bar_area_w)
        x2 = bar_left + int((tun_rt.spec.end_time / dur) * bar_area_w)
        y_row = left_y if tun_rt.spec.side == "left" else right_y
        rect = pygame.Rect(x1, y_row + 2, max(10, x2 - x1), bar_h - 4)
        pygame.draw.rect(surf, (*judge_color(tun_rt.judge), 240), rect, border_radius=5)
    return right_y + bar_h


def draw_result_course_map(surf: pygame.Surface, panel: pygame.Rect, top_y: int, engine: SlalomGameEngine) -> None:
    """リザルト中央のコース全体軌跡・判定マップを描画する。"""
    map_gap = max(14, int(panel.height * 0.035))
    map_h = max(72, int(panel.height * 0.45))
    map_rect = pygame.Rect(panel.left + 36, top_y + map_gap, panel.width - 72, map_h)
    pygame.draw.rect(surf, (24, 29, 42, 220), map_rect, border_radius=10)
    pygame.draw.rect(surf, (60, 70, 90, 170), map_rect, width=1, border_radius=10)
    dur = max(engine.stage.duration_sec, 1e-4)

    for tun_rt in engine.tunnels:
        hand_color = COLOR_LEFT_CYAN if tun_rt.spec.side == "left" else COLOR_RIGHT_MAGENTA
        span = tun_rt.spec.end_time - tun_rt.spec.start_time
        pts = [(map_rect.left + int(((tun_rt.spec.start_time + span * (i / 12.0)) / dur) * map_rect.width), map_rect.top + int(tun_rt.spec.sample(i / 12.0)[0] * map_rect.height)) for i in range(13)]
        if len(pts) >= 2:
            pygame.draw.lines(surf, (*judge_color(tun_rt.judge), 225), False, pts, 7)
            pygame.draw.lines(surf, (*hand_color, 190), False, pts, 2)

    for side, hand_color in (("left", COLOR_LEFT_CYAN), ("right", COLOR_RIGHT_MAGENTA)):
        pts_gate: list[tuple[int, int, JudgeKind]] = []
        for gate_rt in engine.gates:
            spec: GateSideSpec | None = getattr(gate_rt.spec, side)
            side_rt: GateSideRuntime | None = getattr(gate_rt, side)
            if spec is not None and side_rt is not None:
                px = map_rect.left + int((gate_rt.spec.time_sec / dur) * map_rect.width)
                py = map_rect.top + int(spec.x * map_rect.height)
                pts_gate.append((px, py, side_rt.judge))
        if len(pts_gate) >= 2:
            poly = [(p[0], p[1]) for p in pts_gate]
            pygame.draw.lines(surf, (*hand_color, 130), False, poly, 2)
        for px, py, judge in pts_gate:
            pygame.draw.circle(surf, (*judge_color(judge), 245), (px, py), 5)
            pygame.draw.circle(surf, (*hand_color, 210), (px, py), 6, 1)


def draw_result_panel(surf: pygame.Surface, engine: SlalomGameEngine, buttons: list[UIButtonSpec], hover_progress: dict[str, float], mouse_norm: tuple[float, float] | None, font_factory: FontFactory, w: int, h: int) -> None:
    """プレイ終了後のリザルトパネル全体を描画する。"""
    panel = pygame.Rect(int(w * 0.11), int(h * 0.07), int(w * 0.78), int(h * 0.72))
    pygame.draw.rect(surf, (*COLOR_PANEL_BG, 226), panel, border_radius=16)
    pygame.draw.rect(surf, (*COLOR_PANEL_BORDER, 185), panel, width=1, border_radius=16)

    stage = engine.stage
    draw_difficulty_dots(surf, stage.stage_id, panel.left + 32, panel.top + 30, stage.accent_color, stage.difficulty_level)
    hdr_s = font_factory(max(15, int(h * 0.025)), True).render(stage.title, True, COLOR_TEXT_SECONDARY)
    surf.blit(hdr_s, hdr_s.get_rect(midleft=(panel.left + 92, panel.top + 30)))

    draw_result_ring(surf, panel, engine, h)
    timeline_bottom = draw_result_timeline(surf, panel, engine)
    draw_result_course_map(surf, panel, timeline_bottom, engine)

    for btn in buttons:
        prog = hover_progress.get(btn.button_id, 0.0)
        draw_minimal_button(surf, btn, prog, mouse_norm, font_factory, w, h, compact=False)
