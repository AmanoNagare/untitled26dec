"""直線およびカーブ状の連続追従トンネル用判定ストラテジー。"""

from __future__ import annotations

from collections.abc import Callable

from untitled26dec.domain.constants import HandSide, JudgeKind
from untitled26dec.domain.math_utils import clamp, compute_radii_for_width, compute_rect_norm_dist
from untitled26dec.domain.models.finger_state import FingerState
from untitled26dec.domain.models.tunnel_runtime import TunnelRuntime
from untitled26dec.domain.notes.note_judge_strategy import NoteJudgeStrategy

TunnelFinalizeCallback = Callable[[TunnelRuntime, JudgeKind, float, float, float], None]


class TunnelJudgeStrategy(NoteJudgeStrategy):
    """直線およびカーブ状の連続追従トンネル用判定ストラテジー。"""

    def __init__(self, tunnels: list[TunnelRuntime], on_finalize: TunnelFinalizeCallback, clean_threshold: float = 0.65, near_threshold: float = 1.00, vertical_ratio: float = 1.25, entry_grace_sec: float = 0.14, max_outside_streak_sec: float = 0.24, max_total_outside_sec: float = 0.42, max_missed_entry_sec: float = 0.30, severe_exit_dist: float = 1.55) -> None:
        self._tunnels = tunnels
        self._on_finalize = on_finalize
        self._clean_threshold = clean_threshold
        self._near_threshold = near_threshold
        self._vertical_ratio = vertical_ratio
        self._entry_grace_sec = entry_grace_sec
        self._max_outside_streak_sec = max_outside_streak_sec
        self._max_total_outside_sec = max_total_outside_sec
        self._max_missed_entry_sec = max_missed_entry_sec
        self._severe_exit_dist = severe_exit_dist
        self._is_sorted = all(tunnels[i].spec.start_time <= tunnels[i + 1].spec.start_time for i in range(len(tunnels) - 1))
        self._cursor = 0

    def update(self, elapsed: float, fingers: dict[HandSide, FingerState], now_perf: float) -> None:
        """稼働中の各トンネルについて指の追従状態を評価し、失敗または完走を確定する（償却 O(1)）。"""
        n = len(self._tunnels)
        while self._cursor < n and self._tunnels[self._cursor].judge != "pending": self._cursor += 1

        for idx in range(self._cursor, n):
            tun_rt = self._tunnels[idx]
            if tun_rt.judge != "pending": continue

            spec = tun_rt.spec
            if elapsed < spec.start_time:
                tun_rt.live_zone = "idle"
                if self._is_sorted: break
                continue

            step_dt = self._compute_step_dt(tun_rt, elapsed)
            cx, cy = spec.sample_at_time(min(elapsed, spec.end_time))
            since_start = elapsed - spec.start_time
            in_grace = since_start < self._entry_grace_sec
            self._evaluate_finger_zone(tun_rt, fingers[spec.side], cx, cy, step_dt, in_grace)

            if self._should_fail_tunnel(tun_rt, since_start): self._on_finalize(tun_rt, "miss", cx, cy, now_perf)
            elif elapsed >= spec.end_time: self._on_finalize(tun_rt, self._classify_completion(tun_rt), cx, cy, now_perf)

    @staticmethod
    def _compute_step_dt(tun_rt: TunnelRuntime, elapsed: float) -> float:
        """前回評価時刻からの経過差分（フレーム飛び防止クランプ付き）を算出する。"""
        if tun_rt.last_eval_elapsed is None: step_dt = clamp(elapsed - tun_rt.spec.start_time, 0.0, 0.05)
        else: step_dt = clamp(elapsed - tun_rt.last_eval_elapsed, 0.0, 0.15)
        tun_rt.last_eval_elapsed = elapsed
        return step_dt

    def _evaluate_finger_zone(self, tun_rt: TunnelRuntime, finger: FingerState, cx: float, cy: float, step_dt: float, in_grace: bool) -> None:
        """指の現在位置がトンネル中央・外縁・枠外のいずれかを判定し累積値を更新する。"""
        rx, ry = compute_radii_for_width(tun_rt.spec.width, self._vertical_ratio)
        if not (finger.detected and finger.active):
            self._record_outside(tun_rt, step_dt, in_grace, 1.4)
            return

        norm_dist = compute_rect_norm_dist(finger.x, finger.y, cx, cy, rx, ry)
        if norm_dist <= self._clean_threshold:
            tun_rt.entered = True
            tun_rt.outside_streak = 0.0
            tun_rt.live_zone = "clean"
        elif norm_dist <= self._near_threshold:
            tun_rt.entered = True
            tun_rt.touched_edge = True
            tun_rt.outside_streak = 0.0
            tun_rt.live_zone = "near"
        else:
            weight = 2.5 if norm_dist > self._severe_exit_dist else 1.0
            self._record_outside(tun_rt, step_dt, in_grace, weight)

    @staticmethod
    def _record_outside(tun_rt: TunnelRuntime, step_dt: float, in_grace: bool, weight: float) -> None:
        """枠外離脱時のフラグおよび連続・累計離脱時間を更新する。"""
        tun_rt.live_zone = "outside"
        if tun_rt.entered: tun_rt.had_brief_exit = True
        if not in_grace:
            tun_rt.outside_streak += step_dt * weight
            tun_rt.total_outside += step_dt

    def _should_fail_tunnel(self, tun_rt: TunnelRuntime, since_start: float) -> bool:
        """連続離脱・累計離脱・未進入タイムアウトのいずれかで即失敗とするか判定する。"""
        streak_fail = tun_rt.outside_streak >= self._max_outside_streak_sec
        total_fail = tun_rt.total_outside >= self._max_total_outside_sec
        missed_entry = (not tun_rt.entered) and since_start >= self._max_missed_entry_sec
        return streak_fail or total_fail or missed_entry

    def finalize_remaining(self, now_perf: float) -> None:
        """ステージ終了時に未確定のトンネルを終端座標で最終判定する。"""
        for tun_rt in self._tunnels:
            if tun_rt.judge != "pending": continue
            ex, ey = tun_rt.spec.sample(1.0)
            self._on_finalize(tun_rt, self._classify_completion(tun_rt), ex, ey, now_perf)

    @staticmethod
    def _classify_completion(tun_rt: TunnelRuntime) -> JudgeKind:
        """完走時の通過履歴から clean / near / miss を決定する。"""
        if not tun_rt.entered: return "miss"
        if tun_rt.touched_edge or tun_rt.had_brief_exit: return "near"
        return "clean"
