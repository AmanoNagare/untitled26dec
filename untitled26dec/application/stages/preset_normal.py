"""組み込み NORMAL ステージ譜面プリセット定義。"""

from __future__ import annotations

import math
from typing import Any

from untitled26dec.application.stages.preset_builders import compute_duration_sec, make_gate, make_tunnel


def _build_normal_gates(width: float) -> list[dict[str, Any]]:
    """NORMAL 譜面の全ゲート列（フレーズ1〜4）を生成する。"""
    gates = [
        make_gate(2.2, 0.32, 0.55, 0.68, 0.55, width),
        make_gate(3.5, 0.28, 0.50, 0.72, 0.50, width),
        make_gate(4.6, left_x=0.26, left_y=0.46, width=width),
        make_gate(5.5, right_x=0.74, right_y=0.46, width=width),
        make_gate(6.4, left_x=0.32, left_y=0.54, width=width),
        make_gate(7.5, 0.30, 0.54, 0.70, 0.54, width),
    ]
    stagger_times = [8.9, 9.7, 10.5, 11.3, 12.1, 12.9]
    denom = max(1, len(stagger_times) - 1)
    for idx, t in enumerate(stagger_times):
        phase = idx / denom * math.pi
        if idx % 2 == 0:
            lx, ly = 0.25 + 0.12 * math.sin(phase), 0.52 - 0.10 * math.cos(phase)
            gates.append(make_gate(t, left_x=lx, left_y=ly, width=width))
        else:
            rx, ry = 0.75 - 0.12 * math.sin(phase), 0.52 + 0.10 * math.cos(phase)
            gates.append(make_gate(t, right_x=rx, right_y=ry, width=width))

    finale_gates = [
        make_gate(14.2, 0.22, 0.48, 0.78, 0.48, width),
        make_gate(15.4, 0.35, 0.56, 0.65, 0.56, width),
        make_gate(16.4, right_x=0.72, right_y=0.46, width=width),
        make_gate(17.2, left_x=0.28, left_y=0.46, width=width),
        make_gate(18.0, right_x=0.68, right_y=0.56, width=width),
        make_gate(19.0, 0.30, 0.52, 0.70, 0.52, width),
        make_gate(20.3, 0.24, 0.54, 0.64, 0.54, width),
        make_gate(21.5, 0.34, 0.50, 0.74, 0.50, width),
    ]
    gates.extend(finale_gates)
    return gates


def _build_normal_finale_tunnels() -> list[dict[str, Any]]:
    """NORMAL 譜面の終盤両手ロングカーブトンネルを生成する。"""
    left_pts = [(0.0, 0.32, 0.54), (0.35, 0.22, 0.45), (0.70, 0.26, 0.58), (1.0, 0.32, 0.52)]
    right_pts = [(0.0, 0.68, 0.54), (0.35, 0.78, 0.45), (0.70, 0.74, 0.58), (1.0, 0.68, 0.52)]
    return [make_tunnel(23.4, 28.2, "left", 0.19, left_pts), make_tunnel(23.4, 28.2, "right", 0.19, right_pts)]


def generate_normal() -> dict[str, Any]:
    """NORMAL 譜面を生成する（シンコペーション交互配置＋両手ロングカーブ終盤）。"""
    gates = _build_normal_gates(0.18)
    tunnels = _build_normal_finale_tunnels()
    duration = compute_duration_sec(gates, tunnels, outro_sec=1.8)
    return {"stage_id": "normal", "duration_sec": duration, "lead_time_sec": 2.0, "gates": gates, "tunnels": tunnels}
