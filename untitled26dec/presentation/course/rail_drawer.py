"""左右のゲート列を Catmull-Rom 曲線でつなぐ奥行きガイドレール描画ヘルパー。"""

from __future__ import annotations

import pygame

from untitled26dec.domain.math_utils import catmull_rom
from untitled26dec.domain.models import GateRuntime, GateSideSpec
from untitled26dec.presentation.course.projection import project_point


def collect_rail_points(visible_gates: list[GateRuntime], elapsed: float, side: str) -> list[tuple[float, float, float]]:
    """可視範囲ゲートから片手側の中心座標と残り時間タプル列を抽出する。"""
    pts: list[tuple[float, float, float]] = []
    for gate_rt in visible_gates:
        spec: GateSideSpec | None = getattr(gate_rt.spec, side)
        if spec is not None: pts.append((spec.x, spec.y, gate_rt.spec.time_sec - elapsed))
    return pts


def draw_rail_segments(surf: pygame.Surface, visible_pts: list[tuple[float, float, float]], base_color: tuple[int, int, int], lead_time: float, w: int, h: int) -> None:
    """抽出点列を滑らかに補間してガイドレールを描画する（間隔が空きすぎる区間は分断）。"""
    sampled_px: list[tuple[int, int]] = []
    n = len(visible_pts)
    steps = 5
    rail_rgba = (*base_color, 72)
    for i in range(n - 1):
        if visible_pts[i + 1][2] - visible_pts[i][2] > 2.4:
            if len(sampled_px) >= 2: pygame.draw.lines(surf, rail_rgba, False, sampled_px, 2)
            sampled_px.clear()
            continue
        p0, p1 = visible_pts[max(0, i - 1)], visible_pts[i]
        p2, p3 = visible_pts[i + 1], visible_pts[min(n - 1, i + 2)]
        end_step = steps + 1 if i == n - 2 else steps
        for s in range(end_step):
            t = s / steps
            dt = p1[2] + (p2[2] - p1[2]) * t
            if -0.10 <= dt <= lead_time:
                gx = catmull_rom(p0[0], p1[0], p2[0], p3[0], t)
                gy = catmull_rom(p0[1], p1[1], p2[1], p3[1], t)
                sx, sy, _ = project_point(gx, gy, dt, lead_time)
                sampled_px.append((int(sx * w), int(sy * h)))

    if len(sampled_px) >= 2: pygame.draw.lines(surf, rail_rgba, False, sampled_px, 2)
