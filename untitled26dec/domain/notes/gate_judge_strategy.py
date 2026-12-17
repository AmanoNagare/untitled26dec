"""単発および両手同時のスラロームゲート用判定ストラテジー。"""

from __future__ import annotations

from collections.abc import Callable

from untitled26dec.domain.constants import HandSide, JudgeKind
from untitled26dec.domain.math_utils import compute_radii_for_width, compute_rect_norm_dist
from untitled26dec.domain.models.finger_state import FingerState
from untitled26dec.domain.models.gate_runtime import GateRuntime
from untitled26dec.domain.models.gate_side_runtime import GateSideRuntime
from untitled26dec.domain.models.gate_side_spec import GateSideSpec
from untitled26dec.domain.notes.note_judge_strategy import NoteJudgeStrategy

GateFinalizeCallback = Callable[[GateSideRuntime, GateSideSpec, JudgeKind, float], None]


class GateJudgeStrategy(NoteJudgeStrategy):
    """単発および両手同時のスラロームゲート用判定ストラテジー。"""

    def __init__(self, gates: list[GateRuntime], on_finalize: GateFinalizeCallback, judge_window_sec: float = 0.09, clean_threshold: float = 0.60, near_threshold: float = 1.00, vertical_ratio: float = 1.25) -> None:
        self._gates = gates
        self._on_finalize = on_finalize
        self._judge_window_sec = judge_window_sec
        self._clean_threshold = clean_threshold
        self._near_threshold = near_threshold
        self._vertical_ratio = vertical_ratio
        self._is_sorted = all(gates[i].spec.time_sec <= gates[i + 1].spec.time_sec for i in range(len(gates) - 1))
        self._cursor = 0

    @staticmethod
    def _gate_is_settled(gate_rt: GateRuntime) -> bool:
        """左右いずれの有効ゲートも判定確定済みであれば True を返す。"""
        left_done = gate_rt.left is None or gate_rt.left.judge != "pending"
        right_done = gate_rt.right is None or gate_rt.right.judge != "pending"
        return left_done and right_done

    def update(self, elapsed: float, fingers: dict[HandSide, FingerState], now_perf: float) -> None:
        """判定ウィンドウ内の最小正規化距離を追跡し、通過タイミングで確定する（償却 O(1)）。"""
        n = len(self._gates)
        while self._cursor < n and self._gate_is_settled(self._gates[self._cursor]): self._cursor += 1

        for idx in range(self._cursor, n):
            gate_rt = self._gates[idx]
            dt = elapsed - gate_rt.spec.time_sec
            if dt < -self._judge_window_sec:
                if self._is_sorted: break
                continue

            for side in ("left", "right"):
                spec: GateSideSpec | None = getattr(gate_rt.spec, side)
                side_rt: GateSideRuntime | None = getattr(gate_rt, side)
                if spec is not None and side_rt is not None and side_rt.judge == "pending": self._evaluate_gate_side(dt, side_rt, spec, fingers[side], now_perf)

    def _evaluate_gate_side(self, dt: float, side_rt: GateSideRuntime, spec: GateSideSpec, finger: FingerState, now_perf: float) -> None:
        """片手ぶんのゲート距離計測とクリーン／タイムアウト確定を行う。"""
        if abs(dt) <= self._judge_window_sec and finger.detected and finger.active:
            rx, ry = compute_radii_for_width(spec.width, self._vertical_ratio)
            norm_dist = compute_rect_norm_dist(finger.x, finger.y, spec.x, spec.y, rx, ry)
            if norm_dist < side_rt.best_norm_dist: side_rt.best_norm_dist = norm_dist

        if dt >= 0.0 and side_rt.best_norm_dist <= self._clean_threshold: self._on_finalize(side_rt, spec, "clean", now_perf)
        elif dt > self._judge_window_sec: self._on_finalize(side_rt, spec, self._classify(side_rt.best_norm_dist), now_perf)

    def finalize_remaining(self, now_perf: float) -> None:
        """未判定のまま残ったゲートを最良距離に基づいて確定する。"""
        for gate_rt in self._gates:
            for side in ("left", "right"):
                spec: GateSideSpec | None = getattr(gate_rt.spec, side)
                side_rt: GateSideRuntime | None = getattr(gate_rt, side)
                if spec is None or side_rt is None or side_rt.judge != "pending": continue
                self._on_finalize(side_rt, spec, self._classify(side_rt.best_norm_dist), now_perf)

    def _classify(self, best_norm_dist: float) -> JudgeKind:
        """正規化距離から clean / near / miss を分類する。"""
        if best_norm_dist <= self._clean_threshold: return "clean"
        if best_norm_dist <= self._near_threshold: return "near"
        return "miss"
