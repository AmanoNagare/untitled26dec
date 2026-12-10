"""2.5D 奥行きコース・ゲート・連続トンネル・エフェクト描画を担当するミックスイン。"""

from __future__ import annotations

from bisect import bisect_left, bisect_right

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.models import (
    COLOR_AMBER,
    COLOR_CRIMSON,
    COLOR_EMERALD,
    COLOR_LEFT_CYAN,
    COLOR_RIGHT_MAGENTA,
    COLOR_WHITE,
    MIN_LEAD_TIME_SEC,
    FingerState,
    GateRuntime,
    GateSideRuntime,
    GateSideSpec,
    HandSide,
    TunnelRuntime,
    blend_rgb,
    catmull_rom,
    clamp,
)


class CourseRenderMixin:
    """プレイ画面の 2.5D 透視投影・コースガイド・トンネル・ゲート・判定演出を描画するクラス。"""

    DEFAULT_LEAD_SEC = 2.0
    PAST_VISIBLE_SEC = 0.30
    BOOST_WINDOW_SEC = 0.25
    VP_X = 0.50
    VP_Y = 0.42

    def _project(
        self,
        gx: float,
        gy: float,
        dt_until_hit: float,
        lead_time: float = DEFAULT_LEAD_SEC,
    ) -> tuple[float, float, float]:
        """正規化座標 (gx, gy) と到達残り時間から 2.5D 透視投影座標と拡大率を算出する。

        Args:
            gx: ジャスト到達時の正規化 X 座標 (0.0〜1.0)。
            gy: ジャスト到達時の正規化 Y 座標 (0.0〜1.0)。
            dt_until_hit: 到達予定時刻までの残り秒数（0.0 で等倍手前到達）。
            lead_time: 消失点から手前まで流れる先読み表示時間（秒）。
        """
        lead = max(MIN_LEAD_TIME_SEC, lead_time)
        u = 1.0 - (dt_until_hit / lead)
        if u <= 0.0:
            scale = 0.20
        elif u <= 1.0:
            scale = 0.20 + 0.80 * (u ** 1.55)
        else:
            scale = 1.0 + (u - 1.0) * 1.10

        sx = self.VP_X + (gx - self.VP_X) * scale
        sy = self.VP_Y + (gy - self.VP_Y) * scale
        return sx, sy, scale

    @staticmethod
    def _draw_center_fill_gauge(
        surf: pygame.Surface,
        cx: int,
        cy: int,
        half_w: int,
        half_h: int,
        progress: float,
        color: tuple[int, int, int],
        depth_alpha: float,
        border_radius: int,
    ) -> None:
        """枠の中心から相似形に拡大し、100% でジャスト到達を示す半透明フィルゲージを描画する。

        Args:
            surf: 描画先の透過オーバーレイ Surface。
            cx: ゲート／入口枠の中心 X 座標（ピクセル）。
            cy: ゲート／入口枠の中心 Y 座標（ピクセル）。
            half_w: 枠の半幅（ピクセル）。
            half_h: 枠の半高（ピクセル）。
            progress: 充填進捗率 (0.0〜1.0、1.0 でジャスト通過タイミング)。
            color: ゲージの基本 RGB 色。
            depth_alpha: 奥行きフェード用の透過係数 (0.0〜1.0)。
            border_radius: 外枠の角丸半径（ピクセル）。
        """
        p = clamp(progress, 0.0, 1.0)
        if p <= 0.01:
            return
        fill_hw = max(2, int(round(half_w * p)))
        fill_hh = max(2, int(round(half_h * p)))
        fill_alpha = int(clamp((46 + 96 * (p ** 1.15)) * depth_alpha, 16, 152))
        inner_radius = max(1, int(round(border_radius * p)))
        fill_rect = pygame.Rect(cx - fill_hw, cy - fill_hh, fill_hw * 2, fill_hh * 2)
        pygame.draw.rect(surf, (*color, fill_alpha), fill_rect, border_radius=inner_radius)

    @staticmethod
    def _draw_judgement_zone_guides(
        surf: pygame.Surface,
        cx: int,
        cy: int,
        half_w: int,
        half_h: int,
        clean_ratio: float,
        depth_alpha: float,
        border_radius: int = 4,
        active_zone: str | None = None,
    ) -> None:
        """ノーツ枠内に緑（CLEAN）とオレンジ（NEAR）の正確な矩形判定境界を描画する。

        Args:
            surf: 描画先の透過オーバーレイ Surface。
            cx: ノーツ中心 X 座標（ピクセル）。
            cy: ノーツ中心 Y 座標（ピクセル）。
            half_w: NEAR 判定外周（norm_dist=1.0）の半幅（ピクセル）。
            half_h: NEAR 判定外周（norm_dist=1.0）の半高（ピクセル）。
            clean_ratio: CLEAN 判定境界の正規化比率（ゲート 0.60 / トンネル 0.65）。
            depth_alpha: 奥行きフェード用の透過係数 (0.0〜1.0)。
            border_radius: 外枠の角丸半径（ピクセル）。
            active_zone: 指の現在位置が示すライブゾーン（"clean" / "near" / "outside" / None）。
        """
        if half_w < 14 or half_h < 16:
            return

        # 1) 外周（norm_dist = 1.0）: オレンジ（NEAR）ゾーンの外側矩形境界
        inset = 2 if half_w >= 24 else 1
        outer_hw = max(6, half_w - inset)
        outer_hh = max(7, half_h - inset)
        outer_rect = pygame.Rect(cx - outer_hw, cy - outer_hh, outer_hw * 2, outer_hh * 2)
        outer_rad = max(1, border_radius - 1)
        near_focused = active_zone == "near"
        outer_w = 3 if near_focused else (2 if half_w >= 34 else 1)
        outer_alpha = int(clamp((220 if near_focused else 145) * depth_alpha, 28, 245))
        if near_focused:
            pygame.draw.rect(
                surf,
                (*COLOR_AMBER, int(clamp(50 * depth_alpha, 12, 64))),
                outer_rect,
                border_radius=outer_rad,
            )
        pygame.draw.rect(surf, (*COLOR_AMBER, outer_alpha), outer_rect, width=outer_w, border_radius=outer_rad)

        # 2) 内側境界（norm_dist = clean_ratio）: 緑（CLEAN）とオレンジ（NEAR）の矩形境界線
        clean_hw = max(5, int(round(half_w * clean_ratio)))
        clean_hh = max(6, int(round(half_h * clean_ratio)))
        clean_rect = pygame.Rect(cx - clean_hw, cy - clean_hh, clean_hw * 2, clean_hh * 2)
        clean_rad = max(1, int(round(border_radius * clean_ratio)))
        clean_focused = active_zone == "clean"
        inner_w = 3 if clean_focused else 2
        inner_alpha = int(clamp((235 if clean_focused else 175) * depth_alpha, 38, 248))
        if clean_focused:
            pygame.draw.rect(
                surf,
                (*COLOR_EMERALD, int(clamp(56 * depth_alpha, 14, 72))),
                clean_rect,
                border_radius=clean_rad,
            )
        pygame.draw.rect(surf, (*COLOR_EMERALD, inner_alpha), clean_rect, width=inner_w, border_radius=clean_rad)

        # 中央スイートスポットの基準点（十分手前で見やすいときのみ表示）
        if half_w >= 26:
            dot_col = COLOR_EMERALD if not near_focused else COLOR_AMBER
            dot_alpha = int(clamp(180 * depth_alpha, 35, 210))
            pygame.draw.circle(surf, (*dot_col, dot_alpha), (cx, cy), 3 if clean_focused else 2)

    def _draw_subtle_horizon(self, surf: pygame.Surface, w: int, h: int) -> None:
        """奥行き感の基準となる控えめな地平線と消失点マークを描画する。"""
        vp_x = int(self.VP_X * w)
        vp_y = int(self.VP_Y * h)
        pygame.draw.line(surf, (130, 145, 175, 42), (0, vp_y), (w, vp_y), 1)
        pygame.draw.circle(surf, (140, 155, 185, 58), (vp_x, vp_y), max(5, int(min(w, h) * 0.012)), 1)

    def _get_visible_gates(
        self, engine: SlalomGameEngine, min_time: float, max_time: float
    ) -> list[GateRuntime]:
        """二分探索で [min_time, max_time] 内の可視ゲートのみを O(log N + K) で抽出する。

        Args:
            engine: ゲート配列を保持するゲームエンジン。
            min_time: 抽出範囲の下限時刻（秒）。
            max_time: 抽出範囲の上限時刻（秒）。
        """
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

    def _draw_course_rails(
        self, surf: pygame.Surface, engine: SlalomGameEngine, lead_time: float, w: int, h: int
    ) -> None:
        """左右それぞれのゲート列を Catmull-Rom 曲線でつなぐ奥行きガイドレールを描画する。"""
        visible_gates = self._get_visible_gates(
            engine, engine.elapsed - 0.15, engine.elapsed + lead_time + 0.35
        )
        for side, base_color in (("left", COLOR_LEFT_CYAN), ("right", COLOR_RIGHT_MAGENTA)):
            visible_pts = self._collect_rail_points(visible_gates, engine.elapsed, side)
            if len(visible_pts) >= 2:
                self._draw_rail_segments(surf, visible_pts, base_color, lead_time, w, h)

    @staticmethod
    def _collect_rail_points(
        visible_gates: list[GateRuntime], elapsed: float, side: str
    ) -> list[tuple[float, float, float]]:
        """可視範囲ゲートから片手側の中心座標と残り時間タプル列を抽出する。

        Args:
            visible_gates: 二分探索で絞り込まれた可視範囲の GateRuntime 一覧。
            elapsed: ステージ開始からの現在経過時刻（秒）。
            side: 抽出対象の手（"left" または "right"）。
        """
        pts: list[tuple[float, float, float]] = []
        for gate_rt in visible_gates:
            spec: GateSideSpec | None = getattr(gate_rt.spec, side)
            if spec is not None:
                pts.append((spec.x, spec.y, gate_rt.spec.time_sec - elapsed))
        return pts

    def _draw_rail_segments(
        self,
        surf: pygame.Surface,
        visible_pts: list[tuple[float, float, float]],
        base_color: tuple[int, int, int],
        lead_time: float,
        w: int,
        h: int,
    ) -> None:
        """抽出点列を滑らかに補間してガイドレールを描画する（間隔が空きすぎる区間は分断）。"""
        sampled_px: list[tuple[int, int]] = []
        n = len(visible_pts)
        steps = 5
        for i in range(n - 1):
            if visible_pts[i + 1][2] - visible_pts[i][2] > 2.4:
                if len(sampled_px) >= 2:
                    pygame.draw.lines(surf, (*base_color, 72), False, sampled_px, 2)
                sampled_px.clear()
                continue
            p0, p1 = visible_pts[max(0, i - 1)], visible_pts[i]
            p2, p3 = visible_pts[i + 1], visible_pts[min(n - 1, i + 2)]
            # 最終区間のみ t = 1.0 を含めて終端欠けを防ぐ
            end_step = steps + 1 if i == n - 2 else steps
            for s in range(end_step):
                t = s / steps
                dt = p1[2] + (p2[2] - p1[2]) * t
                if -0.10 <= dt <= lead_time:
                    gx = catmull_rom(p0[0], p1[0], p2[0], p3[0], t)
                    gy = catmull_rom(p0[1], p1[1], p2[1], p3[1], t)
                    sx, sy, _ = self._project(gx, gy, dt, lead_time)
                    sampled_px.append((int(sx * w), int(sy * h)))

        if len(sampled_px) >= 2:
            pygame.draw.lines(surf, (*base_color, 72), False, sampled_px, 2)

    def _resolve_tunnel_style(
        self,
        tun_rt: TunnelRuntime,
        hand_color: tuple[int, int, int],
        dt_start: float,
        dt_end: float,
        now_perf: float,
    ) -> tuple[tuple[int, int, int], float]:
        """トンネルの判定状態・通過中ゾーンに応じた描画色とフェード係数を決定する。"""
        if tun_rt.judge == "miss":
            fade = (
                clamp(1.0 - (now_perf - tun_rt.judged_at) / 0.45, 0.18, 1.0)
                if tun_rt.judged_at is not None
                else 0.6
            )
            return COLOR_CRIMSON, fade
        if tun_rt.judge == "clean":
            return COLOR_EMERALD, clamp(1.0 + dt_end / self.PAST_VISIBLE_SEC, 0.0, 1.0)
        if tun_rt.judge == "near":
            col = COLOR_AMBER if int(now_perf * 20) % 2 == 0 else COLOR_WHITE
            return col, clamp(1.0 + dt_end / self.PAST_VISIBLE_SEC, 0.0, 1.0)
        if dt_start <= 0.0 <= dt_end:
            if tun_rt.live_zone == "clean":
                return COLOR_EMERALD, 1.0
            if tun_rt.live_zone in ("near", "outside"):
                col = COLOR_AMBER if int(now_perf * 18) % 2 == 0 else hand_color
                return col, 1.0
        return hand_color, 1.0

    def _sample_tunnel_rings(
        self,
        tun_rt: TunnelRuntime,
        elapsed: float,
        lead_time: float,
        fade: float,
        w: int,
        h: int,
    ) -> list[tuple[int, int, int, int, float, float]]:
        """可視区間内のトンネル断面リング列 (cx, cy, hw, hh, alpha, scale) を奥から手前へ生成する。"""
        spec = tun_rt.spec
        t_near = max(spec.start_time, elapsed)
        t_far = min(spec.end_time, elapsed + lead_time)
        if t_far < t_near:
            return []

        rx_norm, ry_norm = SlalomGameEngine.get_radii_for_width(spec.width)
        slices = 11
        rings: list[tuple[int, int, int, int, float, float]] = []
        for i in range(slices + 1):
            sample_t = t_far + (t_near - t_far) * (i / slices)
            dt_slice = sample_t - elapsed
            gx, gy = spec.sample_at_time(sample_t)
            sx, sy, scale = self._project(gx, gy, dt_slice, lead_time)
            depth_a = clamp(1.0 - (max(0.0, dt_slice) / lead_time) * 0.72, 0.22, 1.0) * fade
            rings.append(
                (int(sx * w), int(sy * h), max(6, int(rx_norm * scale * w)), max(8, int(ry_norm * scale * h)), depth_a, scale)
            )
        return rings

    @staticmethod
    def _draw_tunnel_walls_and_rails(
        surf: pygame.Surface,
        rings: list[tuple[int, int, int, int, float, float]],
        color: tuple[int, int, int],
        fade: float,
    ) -> None:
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

    def _draw_tunnel_rings(
        self,
        surf: pygame.Surface,
        tun_rt: TunnelRuntime,
        rings: list[tuple[int, int, int, int, float, float]],
        color: tuple[int, int, int],
        hand_color: tuple[int, int, int],
        dt_start: float,
        lead_time: float,
    ) -> None:
        """トンネルの断面枠と、最前面入口の中心拡大フィルゲージを描画する。"""
        for idx, (cx, cy, hw, hh, depth_a, scale) in enumerate(rings):
            is_front = idx == len(rings) - 1
            if not (is_front or idx == 0 or idx % 2 == 0):
                continue

            rad = max(2, int(6 * scale))
            rect = pygame.Rect(cx - hw, cy - hh, hw * 2, hh * 2)
            if is_front and tun_rt.judge == "pending":
                if dt_start > 0.0:
                    entry_prog = clamp(1.0 - (dt_start / lead_time), 0.0, 1.0)
                    self._draw_center_fill_gauge(surf, cx, cy, hw, hh, entry_prog, hand_color, depth_a, rad)
                else:
                    pygame.draw.rect(surf, (*color, int(54 * depth_a)), rect, border_radius=rad)

            boost = (
                clamp(1.0 - (max(0.0, dt_start) / self.BOOST_WINDOW_SEC), 0.0, 1.0)
                if (is_front and dt_start >= -0.05 and tun_rt.judge == "pending")
                else 0.0
            )
            frame_w = (3 if boost < 0.3 else 4) if is_front else 1
            frame_col = blend_rgb(color, COLOR_WHITE, (0.28 + boost * 0.45) if is_front else 0.0)
            pygame.draw.rect(surf, (*frame_col, int(depth_a * 240)), rect, width=frame_w, border_radius=rad)
            if is_front and tun_rt.judge == "pending":
                live_zone = tun_rt.live_zone if dt_start <= 0.0 else None
                self._draw_judgement_zone_guides(
                    surf,
                    cx,
                    cy,
                    hw,
                    hh,
                    SlalomGameEngine.TUNNEL_CLEAN_THRESHOLD,
                    depth_a,
                    border_radius=rad,
                    active_zone=live_zone,
                )

    def _draw_tunnels(
        self,
        surf: pygame.Surface,
        engine: SlalomGameEngine,
        lead_time: float,
        now_perf: float,
        w: int,
        h: int,
    ) -> None:
        """可視範囲にあるすべての連続追従トンネルを 2.5D リボンとして描画する。

        Args:
            surf: 描画先の透過オーバーレイ Surface。
            engine: トンネル群と経過時刻を保持するゲームエンジン。
            lead_time: 先読み表示時間（秒）。
            now_perf: 点滅・フェード計算用の単調増加現在時刻（秒）。
            w: 画面幅（ピクセル）。
            h: 画面高さ（ピクセル）。
        """
        for tun_rt in engine.tunnels:
            dt_start = tun_rt.spec.start_time - engine.elapsed
            dt_end = tun_rt.spec.end_time - engine.elapsed
            if dt_start > lead_time or dt_end < -self.PAST_VISIBLE_SEC:
                continue

            hand_color = COLOR_LEFT_CYAN if tun_rt.spec.side == "left" else COLOR_RIGHT_MAGENTA
            color, fade = self._resolve_tunnel_style(tun_rt, hand_color, dt_start, dt_end, now_perf)
            rings = self._sample_tunnel_rings(tun_rt, engine.elapsed, lead_time, fade, w, h)
            if not rings:
                continue

            self._draw_tunnel_walls_and_rails(surf, rings, color, fade)
            self._draw_tunnel_rings(surf, tun_rt, rings, color, hand_color, dt_start, lead_time)

    def _draw_gates(
        self,
        surf: pygame.Surface,
        engine: SlalomGameEngine,
        lead_time: float,
        now_perf: float,
        w: int,
        h: int,
        fingers: dict[HandSide, FingerState] | None = None,
    ) -> None:
        """可視範囲にある全ゲートを O(log N + K) で抽出し、奥から手前へ描画する。

        Args:
            surf: 描画先の透過オーバーレイ Surface。
            engine: ゲート群と経過時刻を保持するゲームエンジン。
            lead_time: 先読み表示時間（秒）。
            now_perf: 判定後エフェクト・点滅用の現在時刻（秒）。
            w: 画面幅（ピクセル）。
            h: 画面高さ（ピクセル）。
            fingers: 接近中ゲートの緑／オレンジ帯ライブ強調に使う現在指状態（任意）。
        """
        visible = self._get_visible_gates(
            engine, engine.elapsed - self.PAST_VISIBLE_SEC, engine.elapsed + lead_time
        )
        for gate_rt in reversed(visible):
            dt = gate_rt.spec.time_sec - engine.elapsed
            for side, hand_color in (("left", COLOR_LEFT_CYAN), ("right", COLOR_RIGHT_MAGENTA)):
                spec: GateSideSpec | None = getattr(gate_rt.spec, side)
                side_rt: GateSideRuntime | None = getattr(gate_rt, side)
                if spec is not None and side_rt is not None:
                    finger = fingers[side] if fingers is not None else None
                    self._draw_single_gate(
                        surf, spec, side_rt, hand_color, dt, lead_time, now_perf, w, h, finger=finger
                    )

    @staticmethod
    def _resolve_gate_style(
        side_rt: GateSideRuntime,
        hand_color: tuple[int, int, int],
        scale: float,
        boost: float,
        now_perf: float,
    ) -> tuple[tuple[int, int, int], int]:
        """ゲートの判定結果に応じた枠色と線幅を返す。"""
        if side_rt.judge == "clean":
            return COLOR_EMERALD, max(3, int(4.5 * scale))
        if side_rt.judge == "near":
            col = COLOR_AMBER if int(now_perf * 22) % 2 == 0 else COLOR_WHITE
            return col, max(3, int(4.0 * scale))
        if side_rt.judge == "miss":
            return COLOR_CRIMSON, max(2, int(3.8 * scale))
        return blend_rgb(hand_color, COLOR_WHITE, boost * 0.50), max(2, int((3.0 + boost * 1.8) * scale))

    @staticmethod
    def _draw_shattered_gate(
        surf: pygame.Surface,
        cx: int,
        cy: int,
        half_w: int,
        half_h: int,
        rgba: tuple[int, int, int, int],
        thickness: int,
        elapsed_since_miss: float,
    ) -> None:
        """ミス確定時にゲート枠が左右へ砕け散る演出を描画する。"""
        drift = int(clamp(elapsed_since_miss / 0.28, 0.0, 1.0) * 26)
        segments = (
            ((cx - half_w - drift, cy - half_h - drift // 2), (cx - half_w - drift // 2, cy - 4)),
            ((cx - half_w - drift // 3, cy + 6), (cx - half_w - drift, cy + half_h + drift // 2)),
            ((cx + half_w + drift, cy - half_h - drift // 2), (cx + half_w + drift // 2, cy - 4)),
            ((cx + half_w + drift // 3, cy + 6), (cx + half_w + drift, cy + half_h + drift // 2)),
        )
        for p1, p2 in segments:
            pygame.draw.line(surf, rgba, p1, p2, thickness)

    def _draw_single_gate(
        self,
        surf: pygame.Surface,
        spec: GateSideSpec,
        side_rt: GateSideRuntime,
        hand_color: tuple[int, int, int],
        dt: float,
        lead_time: float,
        now_perf: float,
        w: int,
        h: int,
        finger: FingerState | None = None,
    ) -> None:
        """片手ゲート1つ分の枠・中心拡大フィルゲージ・緑/オレンジ判定境界・判定後演出を描画する。"""
        sx, sy, scale = self._project(spec.x, spec.y, dt, lead_time)
        cx, cy = int(sx * w), int(sy * h)
        rx, ry = SlalomGameEngine.get_gate_radii(spec)
        half_w, half_h = max(8, int(rx * scale * w)), max(10, int(ry * scale * h))

        depth_alpha = (
            clamp(1.0 - (dt / lead_time) * 0.68, 0.28, 1.0)
            if dt >= 0.0
            else clamp(1.0 + dt / self.PAST_VISIBLE_SEC, 0.0, 1.0)
        )
        boost = clamp(1.0 - (max(0.0, dt) / self.BOOST_WINDOW_SEC), 0.0, 1.0) if dt >= -0.05 else 0.0
        color, thickness = self._resolve_gate_style(side_rt, hand_color, scale, boost, now_perf)
        alpha = int(clamp(depth_alpha * (238 + boost * 17), 40, 255))

        if side_rt.judge == "miss" and side_rt.judged_at is not None:
            self._draw_shattered_gate(surf, cx, cy, half_w, half_h, (*color, alpha), thickness, now_perf - side_rt.judged_at)
            return

        left_x, right_x = cx - half_w, cx + half_w
        top_y, bot_y = cy - half_h, cy + half_h
        frame_rect = pygame.Rect(left_x, top_y, half_w * 2, half_h * 2)
        rad = max(2, int(6 * scale))

        if side_rt.judge == "pending":
            fill_prog = clamp(1.0 - (dt / lead_time), 0.0, 1.0)
            self._draw_center_fill_gauge(surf, cx, cy, half_w, half_h, fill_prog, hand_color, depth_alpha, rad)
            live_zone: str | None = None
            if finger is not None and finger.detected and finger.active and -0.10 <= dt <= 0.45:
                norm_dist = max(abs(finger.x - spec.x) / rx, abs(finger.y - spec.y) / ry)
                if norm_dist <= SlalomGameEngine.CLEAN_THRESHOLD:
                    live_zone = "clean"
                elif norm_dist <= SlalomGameEngine.NEAR_THRESHOLD:
                    live_zone = "near"
            self._draw_judgement_zone_guides(
                surf,
                cx,
                cy,
                half_w,
                half_h,
                SlalomGameEngine.CLEAN_THRESHOLD,
                depth_alpha,
                border_radius=rad,
                active_zone=live_zone,
            )
        elif side_rt.judge in ("clean", "near"):
            post_alpha = int((115 if side_rt.judge == "clean" else 95) * depth_alpha)
            if post_alpha > 2:
                pygame.draw.rect(surf, (*color, post_alpha), frame_rect, border_radius=rad)

        pygame.draw.rect(surf, (*color, alpha), frame_rect, width=thickness, border_radius=rad)
        pygame.draw.line(surf, (*color, alpha), (left_x, top_y), (left_x, bot_y), thickness + 1)
        pygame.draw.line(surf, (*color, alpha), (right_x, top_y), (right_x, bot_y), thickness + 1)

    def _draw_effects(
        self, surf: pygame.Surface, engine: SlalomGameEngine, now_perf: float, w: int, h: int
    ) -> None:
        """判定確定時に発生する波紋リングとパーティクルを描画する。"""
        for ripple in engine.ripples:
            t = clamp((now_perf - ripple.start_time) / ripple.duration, 0.0, 1.0)
            if ripple.blink and int(now_perf * 24) % 2 == 0:
                continue
            radius = max(4, int((0.18 + 0.82 * t) * ripple.max_radius * w))
            pygame.draw.circle(
                surf,
                (*ripple.color, int((1.0 - t) * 215)),
                (int(ripple.x * w), int(ripple.y * h)),
                radius,
                max(1, int((1.0 - t) * 4)),
            )

        for p in engine.particles:
            t = clamp((now_perf - p.start_time) / p.duration, 0.0, 1.0)
            dt = now_perf - p.start_time
            px, py = int((p.x + p.vx * dt) * w), int((p.y + p.vy * dt) * h)
            size = max(1, int(p.size * (1.0 - t)))
            rgba = (*p.color, int((1.0 - t) * 235))
            if p.shard:
                pygame.draw.polygon(surf, rgba, [(px, py - size), (px + size, py + size // 2), (px - size, py + size)])
            else:
                pygame.draw.circle(surf, rgba, (px, py), size)

    def _draw_miss_vignette(
        self, surf: pygame.Surface, engine: SlalomGameEngine, now_perf: float, w: int, h: int
    ) -> None:
        """ミス発生直後に画面外周を赤くフラッシュさせるビネット演出を描画する。"""
        rem = engine.miss_flash_until - now_perf
        if rem <= 0.0:
            return
        strength = clamp(rem / 0.30, 0.0, 1.0)
        border = max(14, int(min(w, h) * 0.04))
        rgba = (*COLOR_CRIMSON, int(115 * strength))
        pygame.draw.rect(surf, rgba, pygame.Rect(0, 0, w, border))
        pygame.draw.rect(surf, rgba, pygame.Rect(0, h - border, w, border))
        pygame.draw.rect(surf, rgba, pygame.Rect(0, border, border, h - 2 * border))
        pygame.draw.rect(surf, rgba, pygame.Rect(w - border, border, border, h - 2 * border))
