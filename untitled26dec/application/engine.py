"""描画ライブラリ非依存の純粋ゲームエンジン（状態管理・判定戦略・エフェクト統合）。"""

from __future__ import annotations

import time
from collections import deque

from untitled26dec.application.effects import EffectSystem
from untitled26dec.application.stage_repository import StageRepository
from untitled26dec.application.strategy_factory import build_gate_side_map, build_note_strategies
from untitled26dec.domain.constants import GameState, HandSide, JudgeKind
from untitled26dec.domain.events import JudgeEvent, StateChangedEvent
from untitled26dec.domain.math_utils import compute_radii_for_width
from untitled26dec.domain.models import (
    FingerState, GateRuntime, GateSideRuntime, GateSideSpec,
    ParticleEffect, RippleEffect, StageData, StageMetadata, TunnelRuntime,
)
from untitled26dec.domain.notes import NoteJudgeStrategy


class SlalomGameEngine:
    """MENU / PLAYING / RESULT の状態遷移・ノーツ判定戦略・ドメインイベント・演出を統括するクラス。"""

    JUDGE_WINDOW_SEC, CLEAN_THRESHOLD, NEAR_THRESHOLD, VERTICAL_RATIO = 0.09, 0.60, 1.00, 1.25
    TUNNEL_CLEAN_THRESHOLD, TUNNEL_ENTRY_GRACE_SEC = 0.65, 0.14
    TUNNEL_MAX_OUTSIDE_STREAK_SEC, TUNNEL_MAX_TOTAL_OUTSIDE_SEC = 0.24, 0.42
    TUNNEL_MAX_MISSED_ENTRY_SEC, TUNNEL_SEVERE_EXIT_DIST = 0.30, 1.55
    MAX_PARTICLES, MAX_RIPPLES = 96, 24

    @classmethod
    def get_radii_for_width(cls, width: float) -> tuple[float, float]:
        return compute_radii_for_width(width, cls.VERTICAL_RATIO)

    @classmethod
    def get_gate_radii(cls, spec: GateSideSpec) -> tuple[float, float]:
        return cls.get_radii_for_width(spec.width)

    def __init__(self, initial_stage_id: str | None = "normal", initial_state: GameState = "playing", repository: StageRepository | None = None) -> None:
        self.repository: StageRepository = repository if repository is not None else StageRepository()
        resolved_id = self._resolve_initial_stage_id(initial_stage_id)

        self.stage: StageData = self.repository.load(resolved_id)
        self.gates: list[GateRuntime] = []
        self.tunnels: list[TunnelRuntime] = []
        self.state: GameState = initial_state
        self.elapsed: float = 0.0
        self.start_perf: float = time.perf_counter()
        self._effects = EffectSystem(self.MAX_RIPPLES, self.MAX_PARTICLES, 42)
        self.events: list[JudgeEvent] = []
        self.state_events: list[StateChangedEvent] = []
        self.trails: dict[HandSide, deque[tuple[float, float]]] = {"left": deque(maxlen=8), "right": deque(maxlen=8)}

        self._strategies: list[NoteJudgeStrategy] = []
        self._bound_gates_id, self._bound_tunnels_id = -1, -1
        self._gate_side_map: dict[int, HandSide] = {}

        if initial_state == "menu": self.return_to_menu(resolved_id)
        else: self.reset(resolved_id)

    @property
    def ripples(self) -> list[RippleEffect]: return self._effects.ripples

    @ripples.setter
    def ripples(self, value: list[RippleEffect]) -> None: self._effects.ripples = value

    @property
    def particles(self) -> list[ParticleEffect]: return self._effects.particles

    @particles.setter
    def particles(self, value: list[ParticleEffect]) -> None: self._effects.particles = value

    @property
    def miss_flash_until(self) -> float: return self._effects.miss_flash_until

    @miss_flash_until.setter
    def miss_flash_until(self, value: float) -> None: self._effects.miss_flash_until = value

    def _resolve_initial_stage_id(self, requested: str | None) -> str:
        """指定ステージが存在しない場合、リポジトリ先頭の有効ステージへフォールバックする。"""
        if requested:
            try:
                self.repository.load(requested)
                return requested
            except FileNotFoundError:
                available = self.repository.list_stages()
                if available: return available[0].stage_id
                raise
        available = self.repository.list_stages()
        return available[0].stage_id if available else "normal"

    def list_available_stages(self) -> list[StageMetadata]:
        return self.repository.list_stages()

    @property
    def is_in_lead_in(self) -> bool:
        return self.state == "playing" and self.stage.lead_in_sec > 0.0 and self.elapsed < self.stage.lead_in_sec

    @property
    def lead_in_remaining(self) -> float:
        return max(0.0, self.stage.lead_in_sec - self.elapsed) if self.is_in_lead_in else 0.0

    def _ensure_strategies(self) -> None:
        """gates / tunnels のリスト差し替え後も各判定ストラテジーの参照を同期維持する。"""
        g_id, t_id = id(self.gates), id(self.tunnels)
        if g_id == self._bound_gates_id and t_id == self._bound_tunnels_id and self._strategies: return
        self._bound_gates_id, self._bound_tunnels_id = g_id, t_id
        self._gate_side_map = build_gate_side_map(self.gates)
        self._strategies = build_note_strategies(self, self.gates, self.tunnels, self._finalize_side, self._finalize_tunnel)

    def _rebuild_runtime(self, stage_id: str) -> None:
        """指定ステージを再読み込みし、ノーツ・軌跡・エフェクトを初期化する。"""
        self.stage = self.repository.load(stage_id)
        self.gates = [GateRuntime(g) for g in self.stage.gates]
        self.tunnels = [TunnelRuntime(t) for t in self.stage.tunnels]
        self.elapsed = 0.0
        self._effects.clear()
        self.events.clear()
        self.trails["left"].clear()
        self.trails["right"].clear()
        self._ensure_strategies()

    def _transition_state(self, new_state: GameState, now_perf: float | None = None) -> None:
        """画面状態を変更し、変化があれば StateChangedEvent を記録する。"""
        if self.state == new_state: return
        ts = time.perf_counter() if now_perf is None else now_perf
        self.state_events.append(StateChangedEvent(self.state, new_state, self.stage.stage_id, ts))
        self.state = new_state

    def select_stage(self, stage_id: str) -> None:
        self.stage = self.repository.load(stage_id)
        self.gates = [GateRuntime(g) for g in self.stage.gates]
        self.tunnels = [TunnelRuntime(t) for t in self.stage.tunnels]
        self._ensure_strategies()

    def return_to_menu(self, stage_id: str | None = None) -> None:
        self._rebuild_runtime(stage_id or self.stage.stage_id)
        self._transition_state("menu")

    def start_game(self, stage_id: str | None = None, now_perf: float | None = None) -> None:
        self.reset(stage_id, now_perf)

    def reset(self, stage_id: str | None = None, now_perf: float | None = None) -> None:
        self._rebuild_runtime(stage_id or self.stage.stage_id)
        self.start_perf = time.perf_counter() if now_perf is None else now_perf
        self._transition_state("playing", self.start_perf)

    def update(self, fingers: dict[HandSide, FingerState], now_perf: float) -> None:
        """1フレームぶんの指軌跡・エフェクト寿命・判定戦略・ステージ終了判定を更新する。"""
        for side in ("left", "right"):
            finger = fingers[side]
            if finger.detected and finger.active: self.trails[side].append((finger.x, finger.y))
            elif len(self.trails[side]) > 0: self.trails[side].popleft()

        self._effects.prune_expired(now_perf)
        if self.state != "playing": return

        self.elapsed = max(0.0, now_perf - self.start_perf)
        self._ensure_strategies()
        for strategy in self._strategies: strategy.update(self.elapsed, fingers, now_perf)

        if self.elapsed >= self.stage.duration_sec:
            for strategy in self._strategies: strategy.finalize_remaining(now_perf)
            self.elapsed = self.stage.duration_sec
            self._transition_state("result", now_perf)

    def _finalize_side(self, side_rt: GateSideRuntime, spec: GateSideSpec, judge: JudgeKind, now_perf: float) -> None:
        side_rt.judge = judge
        side_rt.judged_at = now_perf
        side = self._gate_side_map.get(id(side_rt))
        if side is None: side = "right" if any(g.right is side_rt for g in self.gates) else "left"
        self.events.append(JudgeEvent("gate", side, judge, spec.x, spec.y, spec.width, now_perf))
        self._emit_judge_fx(spec.x, spec.y, spec.width, judge, now_perf)

    def _finalize_tunnel(self, tun_rt: TunnelRuntime, judge: JudgeKind, fx_x: float, fx_y: float, now_perf: float) -> None:
        tun_rt.judge = judge
        tun_rt.judged_at = now_perf
        tun_rt.live_zone = "miss" if judge == "miss" else ("near" if judge == "near" else "clean")
        self.events.append(JudgeEvent("tunnel", tun_rt.spec.side, judge, fx_x, fx_y, tun_rt.spec.width, now_perf))
        self._emit_judge_fx(fx_x, fx_y, tun_rt.spec.width, judge, now_perf)

    def _emit_judge_fx(self, x: float, y: float, width: float, judge: JudgeKind, now_perf: float) -> None:
        self._effects.emit_judge_fx(x, y, width, judge, now_perf)
