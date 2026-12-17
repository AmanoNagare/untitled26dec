"""組み込み EASY ステージ譜面プリセット定義。"""

from __future__ import annotations

from typing import Any

from untitled26dec.application.stages.preset_builders import compute_duration_sec, make_gate, make_tunnel


def generate_easy() -> dict[str, Any]:
    """EASY 譜面を生成する（ゆったりした両手・交互ゲート＋終盤の直線トンネル）。"""
    width = 0.24
    gates = [
        make_gate(2.4, 0.30, 0.54, 0.70, 0.54, width),
        make_gate(4.2, 0.32, 0.52, 0.72, 0.52, width),
        make_gate(6.0, left_x=0.28, left_y=0.50, width=width),
        make_gate(7.6, right_x=0.72, right_y=0.50, width=width),
        make_gate(9.4, 0.35, 0.56, 0.75, 0.56, width),
        make_gate(11.2, 0.27, 0.52, 0.67, 0.52, width),
        make_gate(13.0, left_x=0.25, left_y=0.46, width=width),
        make_gate(14.6, right_x=0.75, right_y=0.46, width=width),
        make_gate(16.6, 0.30, 0.55, 0.70, 0.55, width),
        make_gate(18.4, 0.38, 0.50, 0.78, 0.50, width),
        make_gate(20.2, 0.30, 0.48, 0.70, 0.48, width),
        make_gate(22.0, left_x=0.30, left_y=0.52, width=width),
    ]
    pts = [(0.0, 0.68, 0.52), (1.0, 0.68, 0.52)]
    tunnels = [make_tunnel(24.2, 28.2, "right", 0.24, pts)]
    duration = compute_duration_sec(gates, tunnels, outro_sec=1.8)
    return {"stage_id": "easy", "duration_sec": duration, "lead_time_sec": 2.2, "gates": gates, "tunnels": tunnels}
