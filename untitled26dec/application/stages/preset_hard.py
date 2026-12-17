"""組み込み HARD ステージ譜面プリセット定義。"""

from __future__ import annotations

from typing import Any

from untitled26dec.application.stages.preset_builders import compute_duration_sec, make_gate, make_tunnel


def _build_hard_opening_gates(width: float) -> list[dict[str, Any]]:
    """HARD 譜面の前半高速交互セクション（2.0s〜9.65s）を生成する。"""
    phrase: list[tuple[float, tuple[Any, ...]]] = [
        (2.0, ("L", 0.28, 0.52)),
        (2.6, ("R", 0.72, 0.52)),
        (3.2, ("L", 0.22, 0.44)),
        (3.8, ("R", 0.78, 0.44)),
        (4.5, ("B", 0.28, 0.56, 0.72, 0.56)),
        (5.3, ("B", 0.34, 0.46, 0.66, 0.46)),
        (6.0, ("L", 0.24, 0.58)),
        (6.55, ("R", 0.76, 0.58)),
        (7.1, ("L", 0.34, 0.42)),
        (7.65, ("R", 0.66, 0.42)),
        (8.3, ("B", 0.24, 0.50, 0.76, 0.50)),
        (9.1, ("L", 0.30, 0.54)),
        (9.65, ("R", 0.70, 0.54)),
    ]
    gates: list[dict[str, Any]] = []
    for t, item in phrase:
        if item[0] == "L": gates.append(make_gate(t, left_x=item[1], left_y=item[2], width=width))
        elif item[0] == "R": gates.append(make_gate(t, right_x=item[1], right_y=item[2], width=width))
        else: gates.append(make_gate(t, item[1], item[2], item[3], item[4], width=width))
    return gates


def _build_hard_multitask_section(width: float, tunnel_w: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """HARD 譜面の中盤非対称マルチタスク区間（片手トンネル＋逆手3連ゲート×2）を生成する。"""
    left_pts = [(0.0, 0.26, 0.54), (0.5, 0.20, 0.44), (1.0, 0.28, 0.54)]
    right_pts = [(0.0, 0.74, 0.54), (0.5, 0.80, 0.44), (1.0, 0.72, 0.54)]
    tunnels = [make_tunnel(11.0, 14.4, "left", tunnel_w, left_pts), make_tunnel(15.4, 18.8, "right", tunnel_w, right_pts)]
    gates = [
        make_gate(11.7, right_x=0.72, right_y=0.40, width=width),
        make_gate(12.6, right_x=0.80, right_y=0.56, width=width),
        make_gate(13.5, right_x=0.68, right_y=0.44, width=width),
        make_gate(16.1, left_x=0.28, left_y=0.40, width=width),
        make_gate(17.0, left_x=0.20, left_y=0.56, width=width),
        make_gate(17.9, left_x=0.32, left_y=0.44, width=width),
    ]
    return gates, tunnels


def _build_hard_climax_tunnels(tunnel_w: float) -> list[dict[str, Any]]:
    """HARD 譜面の終盤クライマックス（両手同時トンネル3連発）を生成する。"""
    pairs: list[tuple[float, float, list[tuple[float, float, float]], list[tuple[float, float, float]]]] = [
        (20.2, 22.4, [(0.0, 0.32, 0.56), (0.5, 0.22, 0.46), (1.0, 0.20, 0.42)], [(0.0, 0.68, 0.56), (0.5, 0.78, 0.46), (1.0, 0.80, 0.42)]),
        (23.3, 25.5, [(0.0, 0.36, 0.62), (0.5, 0.28, 0.56), (1.0, 0.34, 0.46)], [(0.0, 0.64, 0.62), (0.5, 0.72, 0.56), (1.0, 0.66, 0.46)]),
        (26.4, 28.6, [(0.0, 0.24, 0.48), (0.5, 0.34, 0.58), (1.0, 0.30, 0.52)], [(0.0, 0.64, 0.48), (0.5, 0.76, 0.58), (1.0, 0.70, 0.52)]),
    ]
    tunnels: list[dict[str, Any]] = []
    for start_t, end_t, left_pts, right_pts in pairs:
        tunnels.append(make_tunnel(start_t, end_t, "left", tunnel_w, left_pts))
        tunnels.append(make_tunnel(start_t, end_t, "right", tunnel_w, right_pts))
    return tunnels


def generate_hard() -> dict[str, Any]:
    """HARD 譜面を生成する（高速交互＋非対称マルチタスク＋両手トンネル3連発）。"""
    gates = _build_hard_opening_gates(0.13)
    mid_gates, mid_tunnels = _build_hard_multitask_section(0.13, 0.15)
    gates.extend(mid_gates)
    tunnels = mid_tunnels + _build_hard_climax_tunnels(0.15)
    duration = compute_duration_sec(gates, tunnels, outro_sec=1.4)
    return {"stage_id": "hard", "duration_sec": duration, "lead_time_sec": 1.8, "gates": gates, "tunnels": tunnels}
