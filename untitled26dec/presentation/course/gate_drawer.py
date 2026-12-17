"""単発・同時ゲートのスタイル解決・砕け散り演出・単体描画ヘルパー。"""

from __future__ import annotations

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import COLOR_AMBER, COLOR_CRIMSON, COLOR_EMERALD, COLOR_WHITE
from untitled26dec.domain.math_utils import blend_rgb, clamp
from untitled26dec.domain.models import FingerState, GateSideRuntime, GateSideSpec
from untitled26dec.presentation.course.projection import BOOST_WINDOW_SEC, PAST_VISIBLE_SEC, project_point
from untitled26dec.presentation.course.zone_guides import draw_center_fill_gauge, draw_judgement_zone_guides


def resolve_gate_style(side_rt: GateSideRuntime, hand_color: tuple[int, int, int], scale: float, boost: float, now_perf: float) -> tuple[tuple[int, int, int], int]:
    """ゲートの判定結果に応じた枠色と線幅を返す。"""
    if side_rt.judge == "clean": return COLOR_EMERALD, max(3, int(4.5 * scale))
    if side_rt.judge == "near":
        col = COLOR_AMBER if int(now_perf * 22) % 2 == 0 else COLOR_WHITE
        return col, max(3, int(4.0 * scale))
    if side_rt.judge == "miss": return COLOR_CRIMSON, max(2, int(3.8 * scale))
    return blend_rgb(hand_color, COLOR_WHITE, boost * 0.50), max(2, int((3.0 + boost * 1.8) * scale))


def draw_shattered_gate(surf: pygame.Surface, cx: int, cy: int, half_w: int, half_h: int, rgba: tuple[int, int, int, int], thickness: int, elapsed_since_miss: float) -> None:
    """ミス確定時にゲート枠が左右へ砕け散る演出を描画する。"""
    drift = int(clamp(elapsed_since_miss / 0.28, 0.0, 1.0) * 26)
    segments = (
        ((cx - half_w - drift, cy - half_h - drift // 2), (cx - half_w - drift // 2, cy - 4)),
        ((cx - half_w - drift // 3, cy + 6), (cx - half_w - drift, cy + half_h + drift // 2)),
        ((cx + half_w + drift, cy - half_h - drift // 2), (cx + half_w + drift // 2, cy - 4)),
        ((cx + half_w + drift // 3, cy + 6), (cx + half_w + drift, cy + half_h + drift // 2)),
    )
    for p1, p2 in segments: pygame.draw.line(surf, rgba, p1, p2, thickness)


def draw_single_gate(surf: pygame.Surface, spec: GateSideSpec, side_rt: GateSideRuntime, hand_color: tuple[int, int, int], dt: float, lead_time: float, now_perf: float, w: int, h: int, finger: FingerState | None = None) -> None:
    """片手ゲート1つ分の枠・中心拡大フィルゲージ・緑/オレンジ判定境界・判定後演出を描画する。"""
    sx, sy, scale = project_point(spec.x, spec.y, dt, lead_time)
    cx, cy = int(sx * w), int(sy * h)
    rx, ry = SlalomGameEngine.get_gate_radii(spec)
    half_w, half_h = max(8, int(rx * scale * w)), max(10, int(ry * scale * h))

    depth_alpha = clamp(1.0 - (dt / lead_time) * 0.68, 0.28, 1.0) if dt >= 0.0 else clamp(1.0 + dt / PAST_VISIBLE_SEC, 0.0, 1.0)
    boost = clamp(1.0 - (max(0.0, dt) / BOOST_WINDOW_SEC), 0.0, 1.0) if dt >= -0.05 else 0.0
    color, thickness = resolve_gate_style(side_rt, hand_color, scale, boost, now_perf)
    alpha = int(clamp(depth_alpha * (238 + boost * 17), 40, 255))

    if side_rt.judge == "miss" and side_rt.judged_at is not None:
        draw_shattered_gate(surf, cx, cy, half_w, half_h, (*color, alpha), thickness, now_perf - side_rt.judged_at)
        return

    left_x, right_x, top_y, bot_y = cx - half_w, cx + half_w, cy - half_h, cy + half_h
    frame_rect = pygame.Rect(left_x, top_y, half_w * 2, half_h * 2)
    rad = max(2, int(6 * scale))

    if side_rt.judge == "pending":
        fill_prog = clamp(1.0 - (dt / lead_time), 0.0, 1.0)
        draw_center_fill_gauge(surf, cx, cy, half_w, half_h, fill_prog, hand_color, depth_alpha, rad)
        live_zone: str | None = None
        if finger is not None and finger.detected and finger.active and -0.10 <= dt <= 0.45:
            norm_dist = max(abs(finger.x - spec.x) / rx, abs(finger.y - spec.y) / ry)
            if norm_dist <= SlalomGameEngine.CLEAN_THRESHOLD: live_zone = "clean"
            elif norm_dist <= SlalomGameEngine.NEAR_THRESHOLD: live_zone = "near"
        draw_judgement_zone_guides(surf, cx, cy, half_w, half_h, SlalomGameEngine.CLEAN_THRESHOLD, depth_alpha, rad, live_zone)
    elif side_rt.judge in ("clean", "near"):
        post_alpha = int((115 if side_rt.judge == "clean" else 95) * depth_alpha)
        if post_alpha > 2: pygame.draw.rect(surf, (*color, post_alpha), frame_rect, border_radius=rad)

    rgba = (*color, alpha)
    pygame.draw.rect(surf, rgba, frame_rect, width=thickness, border_radius=rad)
    pygame.draw.line(surf, rgba, (left_x, top_y), (left_x, bot_y), thickness + 1)
    pygame.draw.line(surf, rgba, (right_x, top_y), (right_x, bot_y), thickness + 1)
