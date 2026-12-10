"""HUD・リードイン待機表示・指カーソル・メニュー・リザルト画面を描画するミックスイン。"""

from __future__ import annotations

import math

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.models import (
    COLOR_AMBER,
    COLOR_CRIMSON,
    COLOR_DIM,
    COLOR_EMERALD,
    COLOR_LEFT_CYAN,
    COLOR_PANEL_BG,
    COLOR_PANEL_BORDER,
    COLOR_RIGHT_MAGENTA,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    COLOR_WHITE,
    FingerState,
    GateSideRuntime,
    GateSideSpec,
    HandSide,
    JudgeKind,
    UIButtonSpec,
    clamp,
)
from untitled26dec.presentation.widgets import draw_stage_card


class UIRenderMixin:
    """メニュー・リザルト・プレイ中 HUD（リードイン・タイムライン・指カーソル・FPS）を描画するクラス。"""

    def _draw_lead_in_indicator(
        self,
        surf: pygame.Surface,
        engine: SlalomGameEngine,
        fingers: dict[HandSide, FingerState],
        now_perf: float,
        w: int,
        h: int,
    ) -> None:
        """プレイ開始直後の準備区間において、ノンバーバル待機リングとカウントダウンバーを描画する。

        Args:
            surf: 描画先の透過オーバーレイ Surface。
            engine: リードイン残り時間を保持するゲームエンジン。
            fingers: 待機リングの構え完了表示に使う左右 FingerState 辞書。
            now_perf: リング脈動アニメーション用の現在時刻（秒）。
            w: 画面幅（ピクセル）。
            h: 画面高さ（ピクセル）。
        """
        if not engine.is_in_lead_in:
            return
        lead_in = max(1e-4, engine.stage.lead_in_sec)
        remaining = engine.lead_in_remaining
        rem_ratio = clamp(remaining / lead_in, 0.0, 1.0)
        fade = clamp(remaining / 0.30, 0.0, 1.0)
        pulse = 0.5 + 0.5 * math.sin(now_perf * 6.5)

        self._draw_lead_in_rings(surf, fingers, fade, pulse, w, h)
        self._draw_lead_in_countdown(surf, rem_ratio, fade, w, h)

    @staticmethod
    def _draw_lead_in_rings(
        surf: pygame.Surface,
        fingers: dict[HandSide, FingerState],
        fade: float,
        pulse: float,
        w: int,
        h: int,
    ) -> None:
        """左右の手を構える目安となるパルスリングを描画する。"""
        base_r = max(24, int(min(w, h) * 0.048))
        for side, norm_x, color in (("left", 0.30, COLOR_LEFT_CYAN), ("right", 0.70, COLOR_RIGHT_MAGENTA)):
            cx, cy = int(norm_x * w), int(0.52 * h)
            ready = fingers[side].detected and fingers[side].active
            if ready:
                pygame.draw.circle(surf, (*color, int(46 * fade)), (cx, cy), base_r)
                pygame.draw.circle(surf, (*color, int(220 * fade)), (cx, cy), base_r, 3)
                pygame.draw.circle(surf, (*COLOR_WHITE, int(190 * fade)), (cx, cy), 5)
            else:
                ring_r = int(base_r * (1.0 + 0.12 * pulse))
                pygame.draw.circle(surf, (*color, int((95 + 55 * pulse) * fade)), (cx, cy), ring_r, 2)
                pygame.draw.circle(surf, (*color, int(130 * fade)), (cx, cy), 4)

    @staticmethod
    def _draw_lead_in_countdown(
        surf: pygame.Surface, rem_ratio: float, fade: float, w: int, h: int
    ) -> None:
        """中央に向かって縮むカウントダウンバーと3点リズムドットを描画する。"""
        bar_max_w = int(w * 0.28)
        bar_w = max(2, int(bar_max_w * rem_ratio))
        bar_y = int(h * 0.74)
        pygame.draw.rect(surf, (70, 80, 100, int(130 * fade)), pygame.Rect((w - bar_max_w) // 2, bar_y, bar_max_w, 5), border_radius=3)
        pygame.draw.rect(surf, (*COLOR_WHITE, int(225 * fade)), pygame.Rect((w - bar_w) // 2, bar_y, bar_w, 5), border_radius=3)

        prog = 1.0 - rem_ratio
        for i in range(3):
            lit = prog >= (i + 1) / 3.5
            col = COLOR_WHITE if lit else COLOR_DIM
            alpha = int((230 if lit else 120) * fade)
            pygame.draw.circle(surf, (*col, alpha), (w // 2 + (i - 1) * 20, bar_y - 16), 4 if lit else 3)

    def _draw_finger_cursors(
        self,
        surf: pygame.Surface,
        engine: SlalomGameEngine,
        fingers: dict[HandSide, FingerState],
        w: int,
        h: int,
    ) -> None:
        """左右の人差し指カーソルと直近8フレームの移動軌跡を描画する。

        Args:
            surf: 描画先の透過オーバーレイ Surface。
            engine: 指軌跡履歴 (trails) を保持するゲームエンジン。
            fingers: 現在の左右 FingerState 辞書。
            w: 画面幅（ピクセル）。
            h: 画面高さ（ピクセル）。
        """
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
            if not finger.detected:
                continue
            cx, cy = int(finger.x * w), int(finger.y * h)
            if finger.active:
                pygame.draw.circle(surf, (*color, 55), (cx, cy), 25)
                pygame.draw.circle(surf, (*color, 130), (cx, cy), 19, 3)
                pygame.draw.circle(surf, (*color, 245), (cx, cy), 15, 2)
                pygame.draw.circle(surf, (*COLOR_WHITE, 250), (cx, cy), 5)
            else:
                # 握りこぶし時は控えめなリングのみ表示して非アクティブ状態を伝達
                pygame.draw.circle(surf, (*color, 64), (cx, cy), 10, 1)

    def _draw_top_timeline(
        self, surf: pygame.Surface, engine: SlalomGameEngine, w: int, h: int
    ) -> None:
        """画面上部にステージ進行バーと確定済み判定ドット／トンネル帯を描画する。"""
        del h
        margin_x = int(w * 0.12)
        bar_w = max(1, w - 2 * margin_x)
        bar_y, bar_h = 18, 4
        dur = max(engine.stage.duration_sec, 1e-4)

        pygame.draw.rect(surf, (70, 78, 96, 160), pygame.Rect(margin_x, bar_y, bar_w, bar_h), border_radius=2)
        fill_w = max(0, int(bar_w * clamp(engine.elapsed / dur, 0.0, 1.0)))
        if fill_w > 0:
            pygame.draw.rect(surf, (*COLOR_WHITE, 230), pygame.Rect(margin_x, bar_y, fill_w, bar_h), border_radius=2)

        for gate_rt in engine.gates:
            gx = margin_x + int(bar_w * (gate_rt.spec.time_sec / dur))
            for offset_y, side in ((-6, "left"), (bar_h + 6, "right")):
                side_rt: GateSideRuntime | None = getattr(gate_rt, side)
                if side_rt is not None and side_rt.judge != "pending":
                    pygame.draw.circle(surf, (*self._judge_color(side_rt.judge), 235), (gx, bar_y + offset_y), 3)

        for tun_rt in engine.tunnels:
            if tun_rt.judge == "pending":
                continue
            x1 = margin_x + int(bar_w * (tun_rt.spec.start_time / dur))
            x2 = margin_x + int(bar_w * (tun_rt.spec.end_time / dur))
            ty = bar_y - 8 if tun_rt.spec.side == "left" else bar_y + bar_h + 4
            pygame.draw.rect(surf, (*self._judge_color(tun_rt.judge), 235), pygame.Rect(x1, ty, max(4, x2 - x1), 4), border_radius=2)

    def _draw_menu(
        self,
        surf: pygame.Surface,
        engine: SlalomGameEngine,
        buttons: list[UIButtonSpec],
        hover_progress: dict[str, float],
        mouse_norm: tuple[float, float] | None,
        w: int,
        h: int,
    ) -> None:
        """タイトルロゴ・動的ステージカード群・START ボタン・操作ヒントを描画する。"""
        del engine
        title_surf = self._render_text(max(36, int(h * 0.080)), True, "Untitled26Dec", COLOR_TEXT_PRIMARY)
        title_rect = title_surf.get_rect(center=(w // 2, int(h * 0.145)))
        surf.blit(title_surf, title_rect)

        line_w = max(120, int(w * 0.14))
        line_y = title_rect.bottom + 10
        pygame.draw.line(surf, (*COLOR_LEFT_CYAN, 210), (w // 2 - line_w // 2, line_y), (w // 2 - 4, line_y), 2)
        pygame.draw.line(surf, (*COLOR_RIGHT_MAGENTA, 210), (w // 2 + 4, line_y), (w // 2 + line_w // 2, line_y), 2)

        sub_surf = self._render_text(max(13, int(h * 0.022)), False, "DUAL-FINGER SLALOM  ·  SELECT COURSE", COLOR_TEXT_SECONDARY)
        surf.blit(sub_surf, sub_surf.get_rect(center=(w // 2, line_y + 22)))

        for btn in buttons:
            prog = hover_progress.get(btn.button_id, 0.0)
            if btn.button_id.startswith("stage:"):
                draw_stage_card(surf, btn, prog, mouse_norm, self._font, w, h)
            else:
                self._draw_button(surf, btn, prog, mouse_norm, w, h, compact=False)

        hint_surf = self._render_text(
            max(12, int(h * 0.019)),
            False,
            "HOLD INDEX FINGER OVER BUTTON (1.0s) OR CLICK   ·   KEYS 1-9 / ENTER / ESC",
            COLOR_TEXT_MUTED,
        )
        surf.blit(hint_surf, hint_surf.get_rect(center=(w // 2, int(h * 0.90))))

    @staticmethod
    def _count_judgements(engine: SlalomGameEngine) -> dict[str, int]:
        """全ゲート・トンネルの clean / near / miss 件数を集計する。"""
        counts = {"clean": 0, "near": 0, "miss": 0}
        for gate_rt in engine.gates:
            for side in ("left", "right"):
                side_rt: GateSideRuntime | None = getattr(gate_rt, side)
                if side_rt is not None and side_rt.judge in counts:
                    counts[side_rt.judge] += 1
        for tun_rt in engine.tunnels:
            if tun_rt.judge in counts:
                counts[tun_rt.judge] += 1
        return counts

    def _draw_result_ring(
        self, surf: pygame.Surface, panel: pygame.Rect, engine: SlalomGameEngine, h: int
    ) -> None:
        """リザルト右上に判定比率を示すノンバーバル円グラフを描画する。"""
        counts = self._count_judgements(engine)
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

    def _draw_result_timeline(
        self, surf: pygame.Surface, panel: pygame.Rect, engine: SlalomGameEngine
    ) -> int:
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
                    pygame.draw.rect(surf, (*self._judge_color(side_rt.judge), 240), pygame.Rect(gx - 4, y_row + 2, 9, bar_h - 4), border_radius=3)

        for tun_rt in engine.tunnels:
            x1 = bar_left + int((tun_rt.spec.start_time / dur) * bar_area_w)
            x2 = bar_left + int((tun_rt.spec.end_time / dur) * bar_area_w)
            y_row = left_y if tun_rt.spec.side == "left" else right_y
            pygame.draw.rect(surf, (*self._judge_color(tun_rt.judge), 240), pygame.Rect(x1, y_row + 2, max(10, x2 - x1), bar_h - 4), border_radius=5)
        return right_y + bar_h

    def _draw_result_course_map(
        self, surf: pygame.Surface, panel: pygame.Rect, top_y: int, engine: SlalomGameEngine
    ) -> None:
        """リザルト中央のコース全体軌跡・判定マップを描画する。"""
        map_gap = max(14, int(panel.height * 0.035))
        map_rect = pygame.Rect(
            panel.left + 36,
            top_y + map_gap,
            panel.width - 72,
            max(72, int(panel.height * 0.45)),
        )
        pygame.draw.rect(surf, (24, 29, 42, 220), map_rect, border_radius=10)
        pygame.draw.rect(surf, (60, 70, 90, 170), map_rect, width=1, border_radius=10)
        dur = max(engine.stage.duration_sec, 1e-4)

        for tun_rt in engine.tunnels:
            hand_color = COLOR_LEFT_CYAN if tun_rt.spec.side == "left" else COLOR_RIGHT_MAGENTA
            pts = [
                (
                    map_rect.left + int(((tun_rt.spec.start_time + (tun_rt.spec.end_time - tun_rt.spec.start_time) * (i / 12.0)) / dur) * map_rect.width),
                    map_rect.top + int(tun_rt.spec.sample(i / 12.0)[0] * map_rect.height),
                )
                for i in range(13)
            ]
            if len(pts) >= 2:
                pygame.draw.lines(surf, (*self._judge_color(tun_rt.judge), 225), False, pts, 7)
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
                pygame.draw.lines(surf, (*hand_color, 130), False, [(p[0], p[1]) for p in pts_gate], 2)
            for px, py, judge in pts_gate:
                pygame.draw.circle(surf, (*self._judge_color(judge), 245), (px, py), 5)
                pygame.draw.circle(surf, (*hand_color, 210), (px, py), 6, 1)

    def _draw_result_panel(
        self,
        surf: pygame.Surface,
        engine: SlalomGameEngine,
        buttons: list[UIButtonSpec],
        hover_progress: dict[str, float],
        mouse_norm: tuple[float, float] | None,
        w: int,
        h: int,
    ) -> None:
        """プレイ終了後のリザルトパネル全体を描画する。

        Args:
            surf: 描画先の透過オーバーレイ Surface。
            engine: 確定済み判定結果を保持するゲームエンジン。
            buttons: RETRY / MENU ボタン仕様一覧。
            hover_progress: 各ボタンの指ホバー充填率 (0.0〜1.0)。
            mouse_norm: マウスの正規化座標（未フォーカス時は None）。
            w: 画面幅（ピクセル）。
            h: 画面高さ（ピクセル）。
        """
        panel = pygame.Rect(int(w * 0.11), int(h * 0.07), int(w * 0.78), int(h * 0.72))
        pygame.draw.rect(surf, (*COLOR_PANEL_BG, 226), panel, border_radius=16)
        pygame.draw.rect(surf, (*COLOR_PANEL_BORDER, 185), panel, width=1, border_radius=16)

        self._draw_difficulty_dots(surf, engine, panel.left + 32, panel.top + 30)
        hdr_s = self._font(max(15, int(h * 0.025)), bold=True).render(engine.stage.title, True, COLOR_TEXT_SECONDARY)
        surf.blit(hdr_s, hdr_s.get_rect(midleft=(panel.left + 92, panel.top + 30)))

        self._draw_result_ring(surf, panel, engine, h)
        timeline_bottom = self._draw_result_timeline(surf, panel, engine)
        self._draw_result_course_map(surf, panel, timeline_bottom, engine)

        for btn in buttons:
            self._draw_button(surf, btn, hover_progress.get(btn.button_id, 0.0), mouse_norm, w, h, compact=False)

    def _draw_fps_badge(self, surf: pygame.Surface, fps: float, w: int, h: int) -> None:
        """画面右下に控えめなフレームレート表示をキャッシュ済みテキストで描画する。"""
        if fps <= 0.0:
            return
        txt = self._render_text(13, False, f"{int(round(fps)):02d} FPS", COLOR_TEXT_MUTED)
        txt.set_alpha(155)
        surf.blit(txt, (w - txt.get_width() - 14, h - txt.get_height() - 10))

    @staticmethod
    def _judge_color(judge: JudgeKind) -> tuple[int, int, int]:
        """判定種別に対応するノンバーバル表現色（緑／オレンジ／赤／グレー）を返す。"""
        if judge == "clean":
            return COLOR_EMERALD
        if judge == "near":
            return COLOR_AMBER
        if judge == "miss":
            return COLOR_CRIMSON
        return COLOR_DIM
