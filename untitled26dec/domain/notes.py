"""ノーツ種別ごとの判定ロジックを分離する Strategy パターン実装。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable

from untitled26dec.domain.models import (
    FingerState,
    GateRuntime,
    GateSideRuntime,
    GateSideSpec,
    HandSide,
    JudgeKind,
    TunnelRuntime,
    clamp,
)


def compute_radii_for_width(width: float, vertical_ratio: float = 1.25) -> tuple[float, float]:
    """当たり判定と描画枠で共通利用する正規化半幅・半高 (rx, ry) を算出する。

    Args:
        width: ゲートまたはトンネルの正規化横幅 (0.0〜1.0)。
        vertical_ratio: 横幅に対する縦方向の比率（既定 1.25）。
    """
    rx = max(width * 0.5, 1e-4)
    ry = max(width * 0.5 * vertical_ratio, 1e-4)
    return rx, ry


def compute_rect_norm_dist(
    x: float, y: float, cx: float, cy: float, rx: float, ry: float
) -> float:
    """矩形ゲート／トンネル枠と1:1一致するチェビシェフ（L∞）正規化距離を返す。

    Args:
        x: 指先の正規化 X 座標。
        y: 指先の正規化 Y 座標。
        cx: 枠中心の正規化 X 座標。
        cy: 枠中心の正規化 Y 座標。
        rx: 枠の正規化半幅。
        ry: 枠の正規化半高。
    """
    return max(abs(x - cx) / rx, abs(y - cy) / ry)


class NoteJudgeStrategy(ABC):
    """1種類のノーツに対する毎フレーム更新・終了時確定の抽象戦略クラス。"""

    @abstractmethod
    def update(
        self,
        elapsed: float,
        fingers: dict[HandSide, FingerState],
        now_perf: float,
    ) -> None:
        """現在の経過時刻と指状態から対象ノーツの判定を進める。

        Args:
            elapsed: ステージ開始からの経過秒数。
            fingers: 左右それぞれの現在の FingerState 辞書。
            now_perf: 判定確定時刻の記録に使う単調増加タイマー値（秒）。
        """

    @abstractmethod
    def finalize_remaining(self, now_perf: float) -> None:
        """ステージ終了時に未確定のノーツをすべて最終判定へ確定させる。

        Args:
            now_perf: 確定時刻として記録する単調増加タイマー値（秒）。
        """


class GateJudgeStrategy(NoteJudgeStrategy):
    """単発および両手同時のスラロームゲート用判定ストラテジー。"""

    def __init__(
        self,
        gates: list[GateRuntime],
        on_finalize: Callable[[GateSideRuntime, GateSideSpec, JudgeKind, float], None],
        judge_window_sec: float = 0.09,
        clean_threshold: float = 0.60,
        near_threshold: float = 1.00,
        vertical_ratio: float = 1.25,
    ) -> None:
        """ゲート判定ストラテジーを初期化する。

        Args:
            gates: 評価対象となる GateRuntime のリスト。
            on_finalize: 判定確定時に呼び出すコールバック関数。
            judge_window_sec: ジャスト時刻の前後で距離計測を行う判定許容幅（秒）。
            clean_threshold: クリーン判定となる正規化距離の上限。
            near_threshold: ギリギリ判定となる正規化距離の上限。
            vertical_ratio: 楕円当たり判定の縦横比率。
        """
        self._gates = gates
        self._on_finalize = on_finalize
        self._judge_window_sec = judge_window_sec
        self._clean_threshold = clean_threshold
        self._near_threshold = near_threshold
        self._vertical_ratio = vertical_ratio
        # 時刻昇順であれば確定済みスキップ＋早期打ち切りで償却 O(1)/フレームにする
        self._is_sorted = all(
            gates[i].spec.time_sec <= gates[i + 1].spec.time_sec for i in range(len(gates) - 1)
        )
        self._cursor = 0

    @staticmethod
    def _gate_is_settled(gate_rt: GateRuntime) -> bool:
        """左右いずれの有効ゲートも判定確定済みであれば True を返す。

        Args:
            gate_rt: 状態確認対象の GateRuntime。
        """
        left_done = gate_rt.left is None or gate_rt.left.judge != "pending"
        right_done = gate_rt.right is None or gate_rt.right.judge != "pending"
        return left_done and right_done

    def update(
        self,
        elapsed: float,
        fingers: dict[HandSide, FingerState],
        now_perf: float,
    ) -> None:
        """判定ウィンドウ内の最小正規化距離を追跡し、通過タイミングで確定する（償却 O(1)）。

        Args:
            elapsed: ステージ開始からの経過秒数。
            fingers: 左右それぞれの現在の FingerState 辞書。
            now_perf: 判定確定時刻の記録に使う単調増加タイマー値（秒）。
        """
        n = len(self._gates)
        while self._cursor < n and self._gate_is_settled(self._gates[self._cursor]):
            self._cursor += 1

        for idx in range(self._cursor, n):
            gate_rt = self._gates[idx]
            dt = elapsed - gate_rt.spec.time_sec
            if dt < -self._judge_window_sec:
                if self._is_sorted:
                    break
                continue

            for side in ("left", "right"):
                spec: GateSideSpec | None = getattr(gate_rt.spec, side)
                side_rt: GateSideRuntime | None = getattr(gate_rt, side)
                if spec is not None and side_rt is not None and side_rt.judge == "pending":
                    self._evaluate_gate_side(dt, side_rt, spec, fingers[side], now_perf)

    def _evaluate_gate_side(
        self,
        dt: float,
        side_rt: GateSideRuntime,
        spec: GateSideSpec,
        finger: FingerState,
        now_perf: float,
    ) -> None:
        """片手ぶんのゲート距離計測とクリーン／タイムアウト確定を行う。

        Args:
            dt: ゲート通過予定時刻からの差分（正が通過後、負が通過前）。
            side_rt: 評価・更新対象となる片手ゲートのランタイム状態。
            spec: ゲートの正規化座標と幅の仕様定義。
            finger: 対応する手（左または右）の現在トラッキング状態。
            now_perf: 判定確定時刻として記録する単調増加タイマー値（秒）。
        """
        if abs(dt) <= self._judge_window_sec and finger.detected and finger.active:
            rx, ry = compute_radii_for_width(spec.width, self._vertical_ratio)
            norm_dist = compute_rect_norm_dist(finger.x, finger.y, spec.x, spec.y, rx, ry)
            if norm_dist < side_rt.best_norm_dist:
                side_rt.best_norm_dist = norm_dist

        # ジャスト時刻以降にクリーン範囲を満たしていれば即確定、ウィンドウ超過時は最良値で確定
        if dt >= 0.0 and side_rt.best_norm_dist <= self._clean_threshold:
            self._on_finalize(side_rt, spec, "clean", now_perf)
        elif dt > self._judge_window_sec:
            self._on_finalize(side_rt, spec, self._classify(side_rt.best_norm_dist), now_perf)

    def finalize_remaining(self, now_perf: float) -> None:
        """未判定のまま残ったゲートを最良距離に基づいて確定する。"""
        for gate_rt in self._gates:
            for side in ("left", "right"):
                spec: GateSideSpec | None = getattr(gate_rt.spec, side)
                side_rt: GateSideRuntime | None = getattr(gate_rt, side)
                if spec is None or side_rt is None or side_rt.judge != "pending":
                    continue
                self._on_finalize(side_rt, spec, self._classify(side_rt.best_norm_dist), now_perf)

    def _classify(self, best_norm_dist: float) -> JudgeKind:
        """正規化距離から clean / near / miss を分類する。

        Args:
            best_norm_dist: 判定ウィンドウ内で記録した最小正規化距離。
        """
        if best_norm_dist <= self._clean_threshold:
            return "clean"
        if best_norm_dist <= self._near_threshold:
            return "near"
        return "miss"


class TunnelJudgeStrategy(NoteJudgeStrategy):
    """直線およびカーブ状の連続追従トンネル用判定ストラテジー。"""

    def __init__(
        self,
        tunnels: list[TunnelRuntime],
        on_finalize: Callable[[TunnelRuntime, JudgeKind, float, float, float], None],
        clean_threshold: float = 0.65,
        near_threshold: float = 1.00,
        vertical_ratio: float = 1.25,
        entry_grace_sec: float = 0.14,
        max_outside_streak_sec: float = 0.24,
        max_total_outside_sec: float = 0.42,
        max_missed_entry_sec: float = 0.30,
        severe_exit_dist: float = 1.55,
    ) -> None:
        """トンネル判定ストラテジーを初期化する。

        Args:
            tunnels: 評価対象となる TunnelRuntime のリスト。
            on_finalize: 判定確定時に呼び出すコールバック関数。
            clean_threshold: 中央クリーン追従とみなす正規化距離上限。
            near_threshold: 外縁ギリギリ追従とみなす正規化距離上限。
            vertical_ratio: 楕円当たり判定の縦横比率。
            entry_grace_sec: 入口進入直後に離脱ペナルティを免除する猶予時間（秒）。
            max_outside_streak_sec: 即失敗となる連続枠外時間の上限（秒）。
            max_total_outside_sec: 即失敗となる累計枠外時間の上限（秒）。
            max_missed_entry_sec: 未進入のまま即失敗とする制限時間（秒）。
            severe_exit_dist: 大きな逸脱として加速ペナルティを掛ける正規化距離閾値。
        """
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
        # 開始時刻昇順であれば確定済みスキップ＋早期打ち切りで償却 O(1)/フレームにする
        self._is_sorted = all(
            tunnels[i].spec.start_time <= tunnels[i + 1].spec.start_time
            for i in range(len(tunnels) - 1)
        )
        self._cursor = 0

    def update(
        self,
        elapsed: float,
        fingers: dict[HandSide, FingerState],
        now_perf: float,
    ) -> None:
        """稼働中の各トンネルについて指の追従状態を評価し、失敗または完走を確定する（償却 O(1)）。

        Args:
            elapsed: ステージ開始からの経過秒数。
            fingers: 左右それぞれの現在の FingerState 辞書。
            now_perf: 判定確定時刻の記録に使う単調増加タイマー値（秒）。
        """
        n = len(self._tunnels)
        while self._cursor < n and self._tunnels[self._cursor].judge != "pending":
            self._cursor += 1

        for idx in range(self._cursor, n):
            tun_rt = self._tunnels[idx]
            if tun_rt.judge != "pending":
                continue

            spec = tun_rt.spec
            if elapsed < spec.start_time:
                tun_rt.live_zone = "idle"
                if self._is_sorted:
                    break
                continue

            step_dt = self._compute_step_dt(tun_rt, elapsed)
            cx, cy = spec.sample_at_time(min(elapsed, spec.end_time))
            since_start = elapsed - spec.start_time
            self._evaluate_finger_zone(
                tun_rt, fingers[spec.side], cx, cy, step_dt, since_start < self._entry_grace_sec
            )

            if self._should_fail_tunnel(tun_rt, since_start):
                self._on_finalize(tun_rt, "miss", cx, cy, now_perf)
            elif elapsed >= spec.end_time:
                self._on_finalize(tun_rt, self._classify_completion(tun_rt), cx, cy, now_perf)

    @staticmethod
    def _compute_step_dt(tun_rt: TunnelRuntime, elapsed: float) -> float:
        """前回評価時刻からの経過差分（フレーム飛び防止クランプ付き）を算出する。"""
        if tun_rt.last_eval_elapsed is None:
            step_dt = clamp(elapsed - tun_rt.spec.start_time, 0.0, 0.05)
        else:
            step_dt = clamp(elapsed - tun_rt.last_eval_elapsed, 0.0, 0.15)
        tun_rt.last_eval_elapsed = elapsed
        return step_dt

    def _evaluate_finger_zone(
        self,
        tun_rt: TunnelRuntime,
        finger: FingerState,
        cx: float,
        cy: float,
        step_dt: float,
        in_grace: bool,
    ) -> None:
        """指の現在位置がトンネル中央・外縁・枠外のいずれかを判定し累積値を更新する。

        Args:
            tun_rt: 更新対象のトンネルランタイム状態。
            finger: 対象となる手の現在トラッキング状態。
            cx: 現在時刻におけるトンネル中心の正規化 X 座標。
            cy: 現在時刻におけるトンネル中心の正規化 Y 座標。
            step_dt: 前回評価からの経過時間差分（秒）。
            in_grace: 入口進入直後の猶予時間内であれば True。
        """
        rx, ry = compute_radii_for_width(tun_rt.spec.width, self._vertical_ratio)

        # 未検出または握りこぶし時は枠外扱いとして強めのペナルティを加算
        if not (finger.detected and finger.active):
            self._record_outside(tun_rt, step_dt, in_grace, weight=1.4)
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
            self._record_outside(tun_rt, step_dt, in_grace, weight=weight)

    @staticmethod
    def _record_outside(
        tun_rt: TunnelRuntime, step_dt: float, in_grace: bool, weight: float
    ) -> None:
        """枠外離脱時のフラグおよび連続・累計離脱時間を更新する。

        Args:
            tun_rt: 更新対象のトンネルランタイム状態。
            step_dt: 今回の評価フレームの経過秒数。
            in_grace: 入口猶予期間中なら True（離脱時間を加算しない）。
            weight: 離脱度合いに応じた連続離脱タイマーへの重み倍率。
        """
        tun_rt.live_zone = "outside"
        if tun_rt.entered:
            tun_rt.had_brief_exit = True
        if not in_grace:
            tun_rt.outside_streak += step_dt * weight
            tun_rt.total_outside += step_dt

    def _should_fail_tunnel(self, tun_rt: TunnelRuntime, since_start: float) -> bool:
        """連続離脱・累計離脱・未進入タイムアウトのいずれかで即失敗とするか判定する。"""
        return (
            tun_rt.outside_streak >= self._max_outside_streak_sec
            or tun_rt.total_outside >= self._max_total_outside_sec
            or (not tun_rt.entered and since_start >= self._max_missed_entry_sec)
        )

    def finalize_remaining(self, now_perf: float) -> None:
        """ステージ終了時に未確定のトンネルを終端座標で最終判定する。"""
        for tun_rt in self._tunnels:
            if tun_rt.judge != "pending":
                continue
            ex, ey = tun_rt.spec.sample(1.0)
            self._on_finalize(tun_rt, self._classify_completion(tun_rt), ex, ey, now_perf)

    @staticmethod
    def _classify_completion(tun_rt: TunnelRuntime) -> JudgeKind:
        """完走時の通過履歴から clean / near / miss を決定する。"""
        if not tun_rt.entered:
            return "miss"
        if tun_rt.touched_edge or tun_rt.had_brief_exit:
            return "near"
        return "clean"
