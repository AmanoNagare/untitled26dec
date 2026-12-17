"""2.5D 奥行きコース・ゲート・連続トンネル・エフェクト描画を担当するミックスイン。"""

from __future__ import annotations

from bisect import bisect_left, bisect_right

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.constants import COLOR_LEFT_CYAN, COLOR_RIGHT_MAGENTA, HandSide
from untitled26dec.domain.models import FingerState, GateRuntime, GateSideRuntime, GateSideSpec, TunnelRuntime
from untitled26dec.presentation.course.effect_drawer import draw_effects, draw_miss_vignette
from untitled26dec.presentation.course.gate_drawer import draw_single_gate
from untitled26dec.presentation.course.projection import (
    BOOST_WINDOW_SEC, DEFAULT_LEAD_SEC, PAST_VISIBLE_SEC, VP_X, VP_Y, draw_subtle_horizon, project_point,
)
from untitled26dec.presentation.course.rail_drawer import collect_rail_points, draw_rail_segments
from untitled26dec.presentation.course.tunnel_drawer import (
    TunnelRing, draw_tunnel_rings, draw_tunnel_walls_and_rails, resolve_tunnel_style, sample_tunnel_rings,
)
from untitled26dec.presentation.course.zone_guides import draw_center_fill_gauge, draw_judgement_zone_guides


class CourseRenderMixin:
    """プレイ画面の 2.5D 透視投影・コースガイド・トンネル・ゲート・判定演出を描画するクラス。"""

    DEFAULT_LEAD_SEC = DEFAULT_LEAD_SEC
    PAST_VISIBLE_SEC = PAST_VISIBLE_SEC
    BOOST_WINDOW_SEC = BOOST_WINDOW_SEC
    VP_X = VP_X
    VP_Y = VP_Y

    def _project(self, gx: float, gy: float, dt_until_hit: float, lead_time: float = DEFAULT_LEAD_SEC) -> tuple[float, float, float]:
        return project_point(gx, gy, dt_until_hit, lead_time)

    @staticmethod
    def _draw_center_fill_gauge(surf: pygame.Surface, cx: int, cy: int, half_w: int, half_h: int, progress: float, color: tuple[int, int, int], depth_alpha: float, border_radius: int) -> None:
        draw_center_fill_gauge(surf, cx, cy, half_w, half_h, progress, color, depth_alpha, border_radius)

    @staticmethod
    def _draw_judgement_zone_guides(surf: pygame.Surface, cx: int, cy: int, half_w: int, half_h: int, clean_ratio: float, depth_alpha: float, border_radius: int = 4, active_zone: str | None = None) -> None:
        draw_judgement_zone_guides(surf, cx, cy, half_w, half_h, clean_ratio, depth_alpha, border_radius, active_zone)

    def _draw_subtle_horizon(self, surf: pygame.Surface, w: int, h: int) -> None:
        draw_subtle_horizon(surf, w, h)

    def _get_visible_gates(self, engine: SlalomGameEngine, min_time: float, max_time: float) -> list[GateRuntime]:
        """二分探索で [min_time, max_time] 内の可視ゲートのみを O(log N + K) で抽出する。"""
        gates = engine.gates
        cache_key = (id(gates), len(gates))
        if getattr(self, "_gate_index_key", None) != cache_key:
            ordered = sorted(gates, key=lambda g: g.spec.time_sec)
            self._gate_index_key = cache_key
            self._sorted_gates: list[GateRuntime] = ordered
            self._sorted_gate_times: list[float] = [g.spec.time_sec for g in ordered]
        lo = bisect_left(self._sorted_gate_times, min_time)
        hi = bisect_right(self._sorted_gate_times, max_time)
        return self._sorted_gates[lo:hi]

    def _draw_course_rails(self, surf: pygame.Surface, engine: SlalomGameEngine, lead_time: float, w: int, h: int) -> None:
        """左右それぞれのゲート列を Catmull-Rom 曲線でつなぐ奥行きガイドレールを描画する。"""
        visible_gates = self._get_visible_gates(engine, engine.elapsed - 0.15, engine.elapsed + lead_time + 0.35)
        for side, base_color in (("left", COLOR_LEFT_CYAN), ("right", COLOR_RIGHT_MAGENTA)):
            visible_pts = collect_rail_points(visible_gates, engine.elapsed, side)
            if len(visible_pts) >= 2: draw_rail_segments(surf, visible_pts, base_color, lead_time, w, h)

    def _resolve_tunnel_style(self, tun_rt: TunnelRuntime, hand_color: tuple[int, int, int], dt_start: float, dt_end: float, now_perf: float) -> tuple[tuple[int, int, int], float]:
        return resolve_tunnel_style(tun_rt, hand_color, dt_start, dt_end, now_perf)

    def _sample_tunnel_rings(self, tun_rt: TunnelRuntime, elapsed: float, lead_time: float, fade: float, w: int, h: int) -> list[TunnelRing]:
        return sample_tunnel_rings(tun_rt, elapsed, lead_time, fade, w, h)

    def _draw_tunnel_rings(self, surf: pygame.Surface, tun_rt: TunnelRuntime, rings: list[TunnelRing], color: tuple[int, int, int], hand_color: tuple[int, int, int], dt_start: float, lead_time: float) -> None:
        draw_tunnel_rings(surf, tun_rt, rings, color, hand_color, dt_start, lead_time)

    def _draw_tunnels(self, surf: pygame.Surface, engine: SlalomGameEngine, lead_time: float, now_perf: float, w: int, h: int) -> None:
        """可視範囲にあるすべての連続追従トンネルを 2.5D リボンとして描画する。"""
        for tun_rt in engine.tunnels:
            dt_start = tun_rt.spec.start_time - engine.elapsed
            dt_end = tun_rt.spec.end_time - engine.elapsed
            if dt_start > lead_time or dt_end < -self.PAST_VISIBLE_SEC: continue
            hand_color = COLOR_LEFT_CYAN if tun_rt.spec.side == "left" else COLOR_RIGHT_MAGENTA
            color, fade = resolve_tunnel_style(tun_rt, hand_color, dt_start, dt_end, now_perf)
            rings = sample_tunnel_rings(tun_rt, engine.elapsed, lead_time, fade, w, h)
            if not rings: continue
            draw_tunnel_walls_and_rails(surf, rings, color, fade)
            draw_tunnel_rings(surf, tun_rt, rings, color, hand_color, dt_start, lead_time)

    def _draw_single_gate(self, surf: pygame.Surface, spec: GateSideSpec, side_rt: GateSideRuntime, hand_color: tuple[int, int, int], dt: float, lead_time: float, now_perf: float, w: int, h: int, finger: FingerState | None = None) -> None:
        draw_single_gate(surf, spec, side_rt, hand_color, dt, lead_time, now_perf, w, h, finger)

    def _draw_gates(self, surf: pygame.Surface, engine: SlalomGameEngine, lead_time: float, now_perf: float, w: int, h: int, fingers: dict[HandSide, FingerState] | None = None) -> None:
        """可視範囲にある全ゲートを O(log N + K) で抽出し、奥から手前へ描画する。"""
        visible = self._get_visible_gates(engine, engine.elapsed - self.PAST_VISIBLE_SEC, engine.elapsed + lead_time)
        for gate_rt in reversed(visible):
            dt = gate_rt.spec.time_sec - engine.elapsed
            for side, hand_color in (("left", COLOR_LEFT_CYAN), ("right", COLOR_RIGHT_MAGENTA)):
                spec: GateSideSpec | None = getattr(gate_rt.spec, side)
                side_rt: GateSideRuntime | None = getattr(gate_rt, side)
                if spec is not None and side_rt is not None:
                    finger = fingers[side] if fingers is not None else None
                    draw_single_gate(surf, spec, side_rt, hand_color, dt, lead_time, now_perf, w, h, finger)

    def _draw_effects(self, surf: pygame.Surface, engine: SlalomGameEngine, now_perf: float, w: int, h: int) -> None:
        draw_effects(surf, engine, now_perf, w, h)

    def _draw_miss_vignette(self, surf: pygame.Surface, engine: SlalomGameEngine, now_perf: float, w: int, h: int) -> None:
        draw_miss_vignette(surf, engine, now_perf, w, h)
