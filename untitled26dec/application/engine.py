"""描画ライブラリ非依存の純粋ゲームエンジン（状態管理・判定戦略・エフェクト制御）。"""

from __future__ import annotations

import math
import random
import time
from collections import deque

from untitled26dec.application.stage_repository import StageRepository
from untitled26dec.domain.events import JudgeEvent, StateChangedEvent
from untitled26dec.domain.models import (
    COLOR_AMBER,
    COLOR_CRIMSON,
    COLOR_EMERALD,
    FingerState,
    GameState,
    GateRuntime,
    GateSideRuntime,
    GateSideSpec,
    HandSide,
    JudgeKind,
    ParticleEffect,
    RippleEffect,
    StageData,
    StageMetadata,
    TunnelRuntime,
)
from untitled26dec.domain.notes import (
    GateJudgeStrategy,
    NoteJudgeStrategy,
    TunnelJudgeStrategy,
    compute_radii_for_width,
)


class SlalomGameEngine:
    """MENU / PLAYING / RESULT の状態遷移・ノーツ判定戦略・ドメインイベント・演出を統括するクラス。"""

    # ゲート判定パラメータ
    JUDGE_WINDOW_SEC = 0.09
    CLEAN_THRESHOLD = 0.60
    NEAR_THRESHOLD = 1.00
    VERTICAL_RATIO = 1.25

    # トンネル判定パラメータ
    TUNNEL_CLEAN_THRESHOLD = 0.65
    TUNNEL_ENTRY_GRACE_SEC = 0.14
    TUNNEL_MAX_OUTSIDE_STREAK_SEC = 0.24
    TUNNEL_MAX_TOTAL_OUTSIDE_SEC = 0.42
    TUNNEL_MAX_MISSED_ENTRY_SEC = 0.30
    TUNNEL_SEVERE_EXIT_DIST = 1.55

    # 描画負荷を抑えるためのエフェクト上限数
    MAX_PARTICLES = 96
    MAX_RIPPLES = 24

    @classmethod
    def get_radii_for_width(cls, width: float) -> tuple[float, float]:
        """指定幅に対する正規化当たり判定半径 (rx, ry) を返す。

        Args:
            width: ゲートまたはトンネルの正規化横幅 (0.0〜1.0)。
        """
        return compute_radii_for_width(width, cls.VERTICAL_RATIO)

    @classmethod
    def get_gate_radii(cls, spec: GateSideSpec) -> tuple[float, float]:
        """当たり判定と描画枠で共通使用するゲートの半幅・半高 (rx, ry) を返す。

        Args:
            spec: 片手ぶんのゲート座標・幅を保持する GateSideSpec。
        """
        return cls.get_radii_for_width(spec.width)

    def __init__(
        self,
        initial_stage_id: str | None = "normal",
        initial_state: GameState = "playing",
        repository: StageRepository | None = None,
    ) -> None:
        """ゲームエンジンを初期化する。

        Args:
            initial_stage_id: 最初に読み込むステージ ID（未指定・不在時は先頭ステージへフォールバック）。
            initial_state: 起動時の初期画面状態（"menu" または "playing"）。
            repository: ステージ JSON 読込に使う StageRepository（省略時は既定ディレクトリを使用）。
        """
        self.repository: StageRepository = repository if repository is not None else StageRepository()
        resolved_id = self._resolve_initial_stage_id(initial_stage_id)

        self.stage: StageData = self.repository.load(resolved_id)
        self.gates: list[GateRuntime] = []
        self.tunnels: list[TunnelRuntime] = []
        self.state: GameState = initial_state
        self.elapsed: float = 0.0
        self.start_perf: float = time.perf_counter()
        self.ripples: list[RippleEffect] = []
        self.particles: list[ParticleEffect] = []
        self.events: list[JudgeEvent] = []
        self.state_events: list[StateChangedEvent] = []
        self.trails: dict[HandSide, deque[tuple[float, float]]] = {
            "left": deque(maxlen=8),
            "right": deque(maxlen=8),
        }
        self.miss_flash_until: float = 0.0
        self._rng = random.Random(42)

        self._strategies: list[NoteJudgeStrategy] = []
        self._bound_gates_id: int = -1
        self._bound_tunnels_id: int = -1
        # 片手ゲートランタイム ID -> "left"/"right" の O(1) 逆引きキャッシュ
        self._gate_side_map: dict[int, HandSide] = {}

        if initial_state == "menu":
            self.return_to_menu(resolved_id)
        else:
            self.reset(resolved_id)

    def _resolve_initial_stage_id(self, requested: str | None) -> str:
        """指定ステージが存在しない場合、リポジトリ先頭の有効ステージへフォールバックする。"""
        if requested:
            try:
                self.repository.load(requested)
                return requested
            except FileNotFoundError:
                available = self.repository.list_stages()
                if available:
                    return available[0].stage_id
                raise
        available = self.repository.list_stages()
        return available[0].stage_id if available else "normal"

    def list_available_stages(self) -> list[StageMetadata]:
        """リポジトリから現在利用可能なステージメタデータ一覧を取得する。"""
        return self.repository.list_stages()

    @property
    def is_in_lead_in(self) -> bool:
        """プレイ開始直後の準備区間（最初のノーツ到来前）であれば True を返す。"""
        return (
            self.state == "playing"
            and self.stage.lead_in_sec > 0.0
            and self.elapsed < self.stage.lead_in_sec
        )

    @property
    def lead_in_remaining(self) -> float:
        """準備区間の残り秒数を返す。"""
        if not self.is_in_lead_in:
            return 0.0
        return max(0.0, self.stage.lead_in_sec - self.elapsed)

    def _ensure_strategies(self) -> None:
        """gates / tunnels のリスト差し替え後も各判定ストラテジーの参照を同期維持する。"""
        g_id = id(self.gates)
        t_id = id(self.tunnels)
        if g_id == self._bound_gates_id and t_id == self._bound_tunnels_id and self._strategies:
            return
        self._bound_gates_id = g_id
        self._bound_tunnels_id = t_id
        self._gate_side_map = {}
        for gate_rt in self.gates:
            if gate_rt.left is not None:
                self._gate_side_map[id(gate_rt.left)] = "left"
            if gate_rt.right is not None:
                self._gate_side_map[id(gate_rt.right)] = "right"
        self._strategies = [
            GateJudgeStrategy(
                gates=self.gates,
                on_finalize=self._finalize_side,
                judge_window_sec=self.JUDGE_WINDOW_SEC,
                clean_threshold=self.CLEAN_THRESHOLD,
                near_threshold=self.NEAR_THRESHOLD,
                vertical_ratio=self.VERTICAL_RATIO,
            ),
            TunnelJudgeStrategy(
                tunnels=self.tunnels,
                on_finalize=self._finalize_tunnel,
                clean_threshold=self.TUNNEL_CLEAN_THRESHOLD,
                near_threshold=self.NEAR_THRESHOLD,
                vertical_ratio=self.VERTICAL_RATIO,
                entry_grace_sec=self.TUNNEL_ENTRY_GRACE_SEC,
                max_outside_streak_sec=self.TUNNEL_MAX_OUTSIDE_STREAK_SEC,
                max_total_outside_sec=self.TUNNEL_MAX_TOTAL_OUTSIDE_SEC,
                max_missed_entry_sec=self.TUNNEL_MAX_MISSED_ENTRY_SEC,
                severe_exit_dist=self.TUNNEL_SEVERE_EXIT_DIST,
            ),
        ]

    def _rebuild_runtime(self, stage_id: str) -> None:
        """指定ステージを再読み込みし、ノーツ・軌跡・エフェクトを初期化する。"""
        self.stage = self.repository.load(stage_id)
        self.gates = [GateRuntime(spec=g) for g in self.stage.gates]
        self.tunnels = [TunnelRuntime(spec=t) for t in self.stage.tunnels]
        self.elapsed = 0.0
        self.ripples.clear()
        self.particles.clear()
        self.events.clear()
        self.trails["left"].clear()
        self.trails["right"].clear()
        self.miss_flash_until = 0.0
        self._ensure_strategies()

    def _transition_state(self, new_state: GameState, now_perf: float | None = None) -> None:
        """画面状態を変更し、変化があれば StateChangedEvent を記録する。"""
        if self.state == new_state:
            return
        ts = time.perf_counter() if now_perf is None else now_perf
        self.state_events.append(
            StateChangedEvent(
                previous_state=self.state,
                new_state=new_state,
                stage_id=self.stage.stage_id,
                timestamp=ts,
            )
        )
        self.state = new_state

    def select_stage(self, stage_id: str) -> None:
        """メニュー画面のまま選択中ステージを切り替える。

        Args:
            stage_id: 切り替え先ステージの識別子。
        """
        self.stage = self.repository.load(stage_id)
        self.gates = [GateRuntime(spec=g) for g in self.stage.gates]
        self.tunnels = [TunnelRuntime(spec=t) for t in self.stage.tunnels]
        self._ensure_strategies()

    def return_to_menu(self, stage_id: str | None = None) -> None:
        """プレイ状態とエフェクトを破棄してメニュー画面へ戻る。

        Args:
            stage_id: 復帰後に選択状態にするステージ ID（省略時は現在のステージを維持）。
        """
        self._rebuild_runtime(stage_id or self.stage.stage_id)
        self._transition_state("menu")

    def start_game(self, stage_id: str | None = None, now_perf: float | None = None) -> None:
        """選択中または指定ステージのプレイを開始する。

        Args:
            stage_id: 開始するステージ ID（省略時は現在選択中のステージ）。
            now_perf: プレイ開始基準時刻となる単調増加タイマー値（省略時は現在時刻）。
        """
        self.reset(stage_id=stage_id, now_perf=now_perf)

    def reset(self, stage_id: str | None = None, now_perf: float | None = None) -> None:
        """ランタイム状態と基準時刻をリセットしてプレイ状態へ遷移する。

        Args:
            stage_id: リセット後に読み込むステージ ID（省略時は現在のステージ）。
            now_perf: 経過時間 0.0 の基準となるタイマー値（テスト時は固定値注入可能）。
        """
        self._rebuild_runtime(stage_id or self.stage.stage_id)
        self.start_perf = time.perf_counter() if now_perf is None else now_perf
        self._transition_state("playing", now_perf=self.start_perf)

    def update(self, fingers: dict[HandSide, FingerState], now_perf: float) -> None:
        """1フレームぶんの指軌跡・エフェクト寿命・判定戦略・ステージ終了判定を更新する。

        Args:
            fingers: 現在の左右それぞれの FingerState 辞書。
            now_perf: 単調増加の現在時刻（秒）。経過時間やエフェクト寿命の基準に使う。
        """
        for side in ("left", "right"):
            finger = fingers[side]
            if finger.detected and finger.active:
                self.trails[side].append((finger.x, finger.y))
            elif len(self.trails[side]) > 0:
                self.trails[side].popleft()

        if self.ripples:
            self.ripples = [r for r in self.ripples if now_perf - r.start_time < r.duration]
        if self.particles:
            self.particles = [p for p in self.particles if now_perf - p.start_time < p.duration]

        if self.state != "playing":
            return

        # 負の経過時間を防ぐため 0.0 で下限クランプ
        self.elapsed = max(0.0, now_perf - self.start_perf)
        self._ensure_strategies()

        for strategy in self._strategies:
            strategy.update(self.elapsed, fingers, now_perf)

        if self.elapsed >= self.stage.duration_sec:
            for strategy in self._strategies:
                strategy.finalize_remaining(now_perf)
            self.elapsed = self.stage.duration_sec
            self._transition_state("result", now_perf=now_perf)

    def _finalize_side(
        self,
        side_rt: GateSideRuntime,
        spec: GateSideSpec,
        judge: JudgeKind,
        now_perf: float,
    ) -> None:
        """片手ゲートの判定を確定し、JudgeEvent と演出エフェクトを発行する。"""
        side_rt.judge = judge
        side_rt.judged_at = now_perf
        side = self._gate_side_map.get(id(side_rt))
        if side is None:
            side = "right" if any(g.right is side_rt for g in self.gates) else "left"
        self.events.append(
            JudgeEvent(
                note_kind="gate",
                side=side,
                judge=judge,
                x=spec.x,
                y=spec.y,
                width=spec.width,
                timestamp=now_perf,
            )
        )
        self._emit_judge_fx(spec.x, spec.y, spec.width, judge, now_perf)

    def _finalize_tunnel(
        self,
        tun_rt: TunnelRuntime,
        judge: JudgeKind,
        fx_x: float,
        fx_y: float,
        now_perf: float,
    ) -> None:
        """トンネルの判定を確定し、JudgeEvent と演出エフェクトを発行する。"""
        tun_rt.judge = judge
        tun_rt.judged_at = now_perf
        tun_rt.live_zone = "miss" if judge == "miss" else ("near" if judge == "near" else "clean")
        self.events.append(
            JudgeEvent(
                note_kind="tunnel",
                side=tun_rt.spec.side,
                judge=judge,
                x=fx_x,
                y=fx_y,
                width=tun_rt.spec.width,
                timestamp=now_perf,
            )
        )
        self._emit_judge_fx(fx_x, fx_y, tun_rt.spec.width, judge, now_perf)

    def _emit_judge_fx(
        self, x: float, y: float, width: float, judge: JudgeKind, now_perf: float
    ) -> None:
        """判定種別に応じた波紋・パーティクル・ミス画面フラッシュを生成する。

        Args:
            x: エフェクト発生中心の正規化 X 座標。
            y: エフェクト発生中心の正規化 Y 座標。
            width: 対象ノーツの正規化幅（波紋最大半径の基準）。
            judge: 確定した判定種別（"clean" / "near" / "miss"）。
            now_perf: エフェクト開始時刻となる単調増加タイマー値（秒）。
        """
        if judge == "clean":
            self._add_ripple(
                RippleEffect(x, y, COLOR_EMERALD, now_perf, duration=0.46, max_radius=width * 0.90)
            )
            self._spawn_particles(x, y, COLOR_EMERALD, now_perf, count=10, shard=False)
        elif judge == "near":
            self._add_ripple(
                RippleEffect(
                    x, y, COLOR_AMBER, now_perf, duration=0.40, max_radius=width * 0.70, blink=True
                )
            )
            self._spawn_particles(x, y, COLOR_AMBER, now_perf, count=6, shard=False)
        else:
            self.miss_flash_until = max(self.miss_flash_until, now_perf + 0.30)
            self._spawn_particles(x, y, COLOR_CRIMSON, now_perf, count=12, shard=True)

    def _add_ripple(self, ripple: RippleEffect) -> None:
        """上限数を守りつつ波紋エフェクトを追加する。"""
        if len(self.ripples) >= self.MAX_RIPPLES:
            self.ripples.pop(0)
        self.ripples.append(ripple)

    def _spawn_particles(
        self,
        x: float,
        y: float,
        color: tuple[int, int, int],
        now_perf: float,
        count: int,
        shard: bool,
    ) -> None:
        """指定座標から放射状にパーティクルを生成し、上限超過分は古い順に破棄する。

        Args:
            x: 発生中心の正規化 X 座標。
            y: 発生中心の正規化 Y 座標。
            color: パーティクルの RGB 色。
            now_perf: 生成時刻（秒）。
            count: 一度に生成するパーティクル個数。
            shard: ミス時の三角形破片スタイルにする場合は True。
        """
        for _ in range(count):
            angle = self._rng.uniform(0.0, 2.0 * math.pi)
            speed = self._rng.uniform(0.11, 0.30 if shard else 0.23)
            self.particles.append(
                ParticleEffect(
                    x=x,
                    y=y,
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed,
                    color=color,
                    start_time=now_perf,
                    duration=self._rng.uniform(0.28, 0.48),
                    size=self._rng.uniform(4.5, 9.5 if shard else 6.5),
                    shard=shard,
                )
            )
        if len(self.particles) > self.MAX_PARTICLES:
            del self.particles[: len(self.particles) - self.MAX_PARTICLES]
