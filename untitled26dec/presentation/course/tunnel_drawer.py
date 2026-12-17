"""連続追従トンネルのスタイル解決・断面サンプリング・側壁/リング描画ヘルパー。"""

from __future__ import annotations

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import COLOR_AMBER, COLOR_CRIMSON, COLOR_EMERALD, COLOR_WHITE
from untitled26dec.domain.math_utils import blend_rgb, clamp
from untitled26dec.domain.models import TunnelRuntime
from untitled26dec.presentation.course.projection import BOOST_WINDOW_SEC, PAST_VISIBLE_SEC, project_point
from untitled26dec.presentation.course.zone_guides import draw_center_fill_gauge, draw_judgement_zone_guides

TunnelRing = tuple[int, int, int, int, float, float]


def resolve_tunnel_style(tun_rt: TunnelRuntime, hand_color: tuple[int, int, int], dt_start: float, dt_end: float, now_perf: float) -> tuple[tuple[int, int, int], float]:
    """トンネルの判定状態・通過中ゾーンに応じた描画色とフェード係数を決定する。"""
    if tun_rt.judge == "miss":
        fade = clamp(1.0 - (now_perf - tun_rt.judged_at) / 0.45, 0.18, 1.0) if tun_rt.judged_at is not None else 0.6
        return COLOR_CRIMSON, fade
    if tun_rt.judge == "clean": return COLOR_EMERALD, clamp(1.0 + dt_end / PAST_VISIBLE_SEC, 0.0, 1.0)
    if tun_rt.judge == "near":
        col = COLOR_AMBER if int(now_perf * 20) % 2 == 0 else COLOR_WHITE
        return col, clamp(1.0 + dt_end / PAST_VISIBLE_SEC, 0.0, 1.0)
    if dt_start <= 0.0 <= dt_end:
        if tun_rt.live_zone == "clean": return COLOR_EMERALD, 1.0
        if tun_rt.live_zone in ("near", "outside"):
            col = COLOR_AMBER if int(now_perf * 18) % 2 == 0 else hand_color
            return col, 1.0
    return hand_color, 1.0


def sample_tunnel_rings(tun_rt: TunnelRuntime, elapsed: float, lead_time: float, fade: float, w: int, h: int) -> list[TunnelRing]:
    """可視区間内のトンネル断面リング列 (cx, cy, hw, hh, alpha, scale) を奥から手前へ生成する。"""
    spec = tun_rt.spec
    t_near, t_far = max(spec.start_time, elapsed), min(spec.end_time, elapsed + lead_time)
    if t_far < t_near: return []

    rx_norm, ry_norm = SlalomGameEngine.get_radii_for_width(spec.width)
    slices = 11
    rings: list[TunnelRing] = []
    for i in range(slices + 1):
        sample_t = t_far + (t_near - t_far) * (i / slices)
        dt_slice = sample_t - elapsed
        gx, gy = spec.sample_at_time(sample_t)
        sx, sy, scale = project_point(gx, gy, dt_slice, lead_time)
        depth_a = clamp(1.0 - (max(0.0, dt_slice) / lead_time) * 0.72, 0.22, 1.0) * fade
        ring = (int(sx * w), int(sy * h), max(6, int(rx_norm * scale * w)), max(8, int(ry_norm * scale * h)), depth_a, scale)
        rings.append(ring)
    return rings


def draw_tunnel_walls_and_rails(surf: pygame.Surface, rings: list[TunnelRing], color: tuple[int, int, int], fade: float) -> None:
    """トンネルの半透明側壁ポリゴンと4隅エッジレールを描画する。"""
    for i in range(len(rings) - 1):
        x1, y1, hw1, hh1, a1, _ = rings[i]
        x2, y2, hw2, hh2, a2, _ = rings[i + 1]
        seg_alpha = int(((a1 + a2) * 0.5) * 40)
        if seg_alpha > 2:
            quad_l = [(x1 - hw1, y1 - hh1), (x2 - hw2, y2 - hh2), (x2 - hw2, y2 + hh2), (x1 - hw1, y1 + hh1)]
            quad_r = [(x1 + hw1, y1 - hh1), (x2 + hw2, y2 - hh2), (x2 + hw2, y2 + hh2), (x1 + hw1, y1 + hh1)]
            pygame.draw.polygon(surf, (*color, seg_alpha), quad_l)
            pygame.draw.polygon(surf, (*color, seg_alpha), quad_r)

    if len(rings) >= 2:
        rail_alpha = int(195 * fade)
        for sx_sign, sy_sign in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            rail = [(r[0] + sx_sign * r[2], r[1] + sy_sign * r[3]) for r in rings]
            pygame.draw.lines(surf, (*color, rail_alpha), False, rail, 2)


def draw_tunnel_rings(surf: pygame.Surface, tun_rt: TunnelRuntime, rings: list[TunnelRing], color: tuple[int, int, int], hand_color: tuple[int, int, int], dt_start: float, lead_time: float) -> None:
    """トンネルの断面枠と、最前面入口の中心拡大フィルゲージを描画する。"""
    last_idx = len(rings) - 1
    for idx, (cx, cy, hw, hh, depth_a, scale) in enumerate(rings):
        is_front = idx == last_idx
        if not (is_front or idx == 0 or idx % 2 == 0): continue

        rad = max(2, int(6 * scale))
        rect = pygame.Rect(cx - hw, cy - hh, hw * 2, hh * 2)
        if is_front and tun_rt.judge == "pending":
            if dt_start > 0.0:
                entry_prog = clamp(1.0 - (dt_start / lead_time), 0.0, 1.0)
                draw_center_fill_gauge(surf, cx, cy, hw, hh, entry_prog, hand_color, depth_a, rad)
            else: pygame.draw.rect(surf, (*color, int(54 * depth_a)), rect, border_radius=rad)

        in_boost = is_front and dt_start >= -0.05 and tun_rt.judge == "pending"
        boost = clamp(1.0 - (max(0.0, dt_start) / BOOST_WINDOW_SEC), 0.0, 1.0) if in_boost else 0.0
        frame_w = (3 if boost < 0.3 else 4) if is_front else 1
        frame_col = blend_rgb(color, COLOR_WHITE, (0.28 + boost * 0.45) if is_front else 0.0)
        pygame.draw.rect(surf, (*frame_col, int(depth_a * 240)), rect, width=frame_w, border_radius=rad)
        if is_front and tun_rt.judge == "pending":
            live_zone = tun_rt.live_zone if dt_start <= 0.0 else None
            draw_judgement_zone_guides(surf, cx, cy, hw, hh, SlalomGameEngine.TUNNEL_CLEAN_THRESHOLD, depth_a, rad, live_zone)
