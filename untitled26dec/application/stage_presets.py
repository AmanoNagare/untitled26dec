"""組み込み3ステージ（EASY / NORMAL / HARD）の譜面プリセット定義。"""

from __future__ import annotations

import math
from typing import Any, Literal

DEFAULT_OUTRO_SEC = 2.0
HandSide = Literal["left", "right"]


def clamp(value: float, low: float, high: float) -> float:
    """数値を [low, high] の範囲に収める。"""
    return max(low, min(high, value))


def round_coord(value: float) -> float:
    """座標値を小数第4位で丸める。"""
    return round(value, 4)


def compute_duration_sec(
    gates: list[dict[str, Any]],
    tunnels: list[dict[str, Any]],
    outro_sec: float = DEFAULT_OUTRO_SEC,
    min_duration: float = 0.0,
) -> float:
    """最終ノーツ・トンネル終端と余韻からステージ総時間を算出する。

    Args:
        gates: ゲート定義辞書のリスト。
        tunnels: トンネル定義辞書のリスト。
        outro_sec: 最終ノーツ後に設ける余韻秒数。
        min_duration: 最低限確保したいステージ総時間（秒）。
    """
    ends = [float(g["time"]) for g in gates] + [float(t["end_time"]) for t in tunnels]
    last_end = max(ends) if ends else 0.0
    return round(max(min_duration, last_end + outro_sec), 3)


def _clamp_side_xy(x: float, y: float, width: float) -> tuple[float, float]:
    """画面端からはみ出さない安全余白内にゲート／トンネル中心座標を収める。"""
    half_w = width * 0.5
    margin_x = half_w + 0.04
    margin_y = 0.17
    return clamp(x, margin_x, 1.0 - margin_x), clamp(y, margin_y, 1.0 - margin_y)


def make_gate(
    time_sec: float,
    left_x: float | None = None,
    left_y: float | None = None,
    right_x: float | None = None,
    right_y: float | None = None,
    width: float = 0.18,
) -> dict[str, Any]:
    """左右片側または両手同時の正規化ゲート辞書を生成し、左右の重なりも自動補正する。

    Args:
        time_sec: ゲート通過のジャスト時刻（秒）。
        left_x: 左手ゲート中心の正規化 X 座標（右手のみの場合は None）。
        left_y: 左手ゲート中心の正規化 Y 座標（右手のみの場合は None）。
        right_x: 右手ゲート中心の正規化 X 座標（左手のみの場合は None）。
        right_y: 右手ゲート中心の正規化 Y 座標（左手のみの場合は None）。
        width: ゲートの正規化横幅 (0.0〜1.0)。
    """
    has_left = left_x is not None and left_y is not None
    has_right = right_x is not None and right_y is not None
    if not has_left and not has_right:
        raise ValueError("Gate must define at least one hand side.")

    lx, ly = _clamp_side_xy(float(left_x), float(left_y), width) if has_left else (None, None)
    rx, ry = _clamp_side_xy(float(right_x), float(right_y), width) if has_right else (None, None)

    # 両手ゲート同士が重ならないよう最小間隔を確保
    if lx is not None and rx is not None:
        margin_x = width * 0.5 + 0.04
        min_gap = width + 0.04
        if rx - lx < min_gap:
            mid = clamp((lx + rx) * 0.5, margin_x + min_gap * 0.5, 1.0 - margin_x - min_gap * 0.5)
            lx = mid - min_gap * 0.5
            rx = mid + min_gap * 0.5

    return {
        "time": round(time_sec, 3),
        "left": (
            {"x": round_coord(lx), "y": round_coord(ly), "width": round_coord(width)}
            if lx is not None and ly is not None
            else None
        ),
        "right": (
            {"x": round_coord(rx), "y": round_coord(ry), "width": round_coord(width)}
            if rx is not None and ry is not None
            else None
        ),
    }


def make_tunnel(
    start_time: float,
    end_time: float,
    side: HandSide,
    width: float,
    waypoints: list[tuple[float, float, float]],
) -> dict[str, Any]:
    """正規化済みウェイポイント列 (u, x, y) から連続追従トンネル辞書を生成する。

    Args:
        start_time: トンネル入口の開始時刻（秒）。
        end_time: トンネル出口の終了時刻（秒、start_time より大きいこと）。
        side: 対象となる手（"left" または "right"）。
        width: トンネル断面の正規化横幅 (0.0〜1.0)。
        waypoints: (進捗率 u, x, y) のタプル列（2点以上必須）。
    """
    if end_time <= start_time:
        raise ValueError("Tunnel end_time must exceed start_time.")
    if len(waypoints) < 2:
        raise ValueError("Tunnel requires at least 2 waypoints.")

    clamped_path: list[dict[str, float]] = []
    for u, x, y in waypoints:
        cx, cy = _clamp_side_xy(x, y, width)
        clamped_path.append(
            {"t": round_coord(clamp(u, 0.0, 1.0)), "x": round_coord(cx), "y": round_coord(cy)}
        )
    clamped_path[0]["t"] = 0.0
    clamped_path[-1]["t"] = 1.0

    return {
        "start_time": round(start_time, 3),
        "end_time": round(end_time, 3),
        "side": side,
        "width": round_coord(width),
        "path": clamped_path,
    }


def generate_easy() -> dict[str, Any]:
    """EASY 譜面を生成する（ゆったりした両手・交互ゲート＋終盤の直線トンネル）。"""
    width = 0.24
    gates = [
        # セクション1: ウォームアップ
        make_gate(2.4, 0.30, 0.54, 0.70, 0.54, width),
        make_gate(4.2, 0.32, 0.52, 0.72, 0.52, width),
        make_gate(6.0, left_x=0.28, left_y=0.50, width=width),
        make_gate(7.6, right_x=0.72, right_y=0.50, width=width),
        # セクション2: 緩やかな左右スイープ
        make_gate(9.4, 0.35, 0.56, 0.75, 0.56, width),
        make_gate(11.2, 0.27, 0.52, 0.67, 0.52, width),
        make_gate(13.0, left_x=0.25, left_y=0.46, width=width),
        make_gate(14.6, right_x=0.75, right_y=0.46, width=width),
        # セクション3: 平行カーブからフィナーレへ
        make_gate(16.6, 0.30, 0.55, 0.70, 0.55, width),
        make_gate(18.4, 0.38, 0.50, 0.78, 0.50, width),
        make_gate(20.2, 0.30, 0.48, 0.70, 0.48, width),
        make_gate(22.0, left_x=0.30, left_y=0.52, width=width),
    ]
    tunnels = [
        make_tunnel(24.2, 28.2, "right", 0.24, [(0.0, 0.68, 0.52), (1.0, 0.68, 0.52)]),
    ]
    return {
        "stage_id": "easy",
        "duration_sec": compute_duration_sec(gates, tunnels, outro_sec=1.8),
        "lead_time_sec": 2.2,
        "gates": gates,
        "tunnels": tunnels,
    }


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
    # フレーズ2: 交互ウェーブ配置
    stagger_times = [8.9, 9.7, 10.5, 11.3, 12.1, 12.9]
    for idx, t in enumerate(stagger_times):
        phase = idx / max(1, len(stagger_times) - 1) * math.pi
        if idx % 2 == 0:
            gates.append(
                make_gate(t, left_x=0.25 + 0.12 * math.sin(phase), left_y=0.52 - 0.10 * math.cos(phase), width=width)
            )
        else:
            gates.append(
                make_gate(t, right_x=0.75 - 0.12 * math.sin(phase), right_y=0.52 + 0.10 * math.cos(phase), width=width)
            )

    # フレーズ3〜4: 対称ブレスと終盤への導入
    gates.extend([
        make_gate(14.2, 0.22, 0.48, 0.78, 0.48, width),
        make_gate(15.4, 0.35, 0.56, 0.65, 0.56, width),
        make_gate(16.4, right_x=0.72, right_y=0.46, width=width),
        make_gate(17.2, left_x=0.28, left_y=0.46, width=width),
        make_gate(18.0, right_x=0.68, right_y=0.56, width=width),
        make_gate(19.0, 0.30, 0.52, 0.70, 0.52, width),
        make_gate(20.3, 0.24, 0.54, 0.64, 0.54, width),
        make_gate(21.5, 0.34, 0.50, 0.74, 0.50, width),
    ])
    return gates


def _build_normal_finale_tunnels() -> list[dict[str, Any]]:
    """NORMAL 譜面の終盤両手ロングカーブトンネルを生成する。"""
    return [
        make_tunnel(
            23.4, 28.2, "left", 0.19,
            [(0.0, 0.32, 0.54), (0.35, 0.22, 0.45), (0.70, 0.26, 0.58), (1.0, 0.32, 0.52)],
        ),
        make_tunnel(
            23.4, 28.2, "right", 0.19,
            [(0.0, 0.68, 0.54), (0.35, 0.78, 0.45), (0.70, 0.74, 0.58), (1.0, 0.68, 0.52)],
        ),
    ]


def generate_normal() -> dict[str, Any]:
    """NORMAL 譜面を生成する（シンコペーション交互配置＋両手ロングカーブ終盤）。"""
    gates = _build_normal_gates(width=0.18)
    tunnels = _build_normal_finale_tunnels()
    return {
        "stage_id": "normal",
        "duration_sec": compute_duration_sec(gates, tunnels, outro_sec=1.8),
        "lead_time_sec": 2.0,
        "gates": gates,
        "tunnels": tunnels,
    }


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
        if item[0] == "L":
            gates.append(make_gate(t, left_x=item[1], left_y=item[2], width=width))
        elif item[0] == "R":
            gates.append(make_gate(t, right_x=item[1], right_y=item[2], width=width))
        else:
            gates.append(make_gate(t, item[1], item[2], item[3], item[4], width=width))
    return gates


def _build_hard_multitask_section(
    width: float, tunnel_w: float
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """HARD 譜面の中盤非対称マルチタスク区間（片手トンネル＋逆手3連ゲート×2）を生成する。"""
    tunnels = [
        make_tunnel(11.0, 14.4, "left", tunnel_w, [(0.0, 0.26, 0.54), (0.5, 0.20, 0.44), (1.0, 0.28, 0.54)]),
        make_tunnel(15.4, 18.8, "right", tunnel_w, [(0.0, 0.74, 0.54), (0.5, 0.80, 0.44), (1.0, 0.72, 0.54)]),
    ]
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
    gates = _build_hard_opening_gates(width=0.13)
    mid_gates, mid_tunnels = _build_hard_multitask_section(width=0.13, tunnel_w=0.15)
    gates.extend(mid_gates)
    tunnels = mid_tunnels + _build_hard_climax_tunnels(tunnel_w=0.15)
    return {
        "stage_id": "hard",
        "duration_sec": compute_duration_sec(gates, tunnels, outro_sec=1.4),
        "lead_time_sec": 1.8,
        "gates": gates,
        "tunnels": tunnels,
    }
