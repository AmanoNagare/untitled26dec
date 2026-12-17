"""ゲームエンジン用のノーツ判定ストラテジーおよび片手ゲート逆引きマップ生成ヘルパー。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from untitled26dec.domain.constants import HandSide, JudgeKind
from untitled26dec.domain.models import GateRuntime, GateSideRuntime, GateSideSpec, TunnelRuntime
from untitled26dec.domain.notes import GateJudgeStrategy, NoteJudgeStrategy, TunnelJudgeStrategy

GateCallback = Callable[[GateSideRuntime, GateSideSpec, JudgeKind, float], None]
TunnelCallback = Callable[[TunnelRuntime, JudgeKind, float, float, float], None]


def build_gate_side_map(gates: list[GateRuntime]) -> dict[int, HandSide]:
    """GateSideRuntime のオブジェクト ID から左右 (left/right) を O(1) 逆引きする辞書を作る。"""
    side_map: dict[int, HandSide] = {}
    for gate_rt in gates:
        if gate_rt.left is not None: side_map[id(gate_rt.left)] = "left"
        if gate_rt.right is not None: side_map[id(gate_rt.right)] = "right"
    return side_map


def build_note_strategies(engine_cls: Any, gates: list[GateRuntime], tunnels: list[TunnelRuntime], on_gate: GateCallback, on_tunnel: TunnelCallback) -> list[NoteJudgeStrategy]:
    """SlalomGameEngine の判定定数を用いてゲート・トンネル両ストラテジーを構築する。"""
    gate_strat = GateJudgeStrategy(gates, on_gate, engine_cls.JUDGE_WINDOW_SEC, engine_cls.CLEAN_THRESHOLD, engine_cls.NEAR_THRESHOLD, engine_cls.VERTICAL_RATIO)
    tun_strat = TunnelJudgeStrategy(tunnels, on_tunnel, engine_cls.TUNNEL_CLEAN_THRESHOLD, engine_cls.NEAR_THRESHOLD, engine_cls.VERTICAL_RATIO, engine_cls.TUNNEL_ENTRY_GRACE_SEC, engine_cls.TUNNEL_MAX_OUTSIDE_STREAK_SEC, engine_cls.TUNNEL_MAX_TOTAL_OUTSIDE_SEC, engine_cls.TUNNEL_MAX_MISSED_ENTRY_SEC, engine_cls.TUNNEL_SEVERE_EXIT_DIST)
    return [gate_strat, tun_strat]
