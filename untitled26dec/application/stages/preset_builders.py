"""組み込みステージプリセット用の共通ビルダ関数群。"""

from __future__ import annotations

from typing import Any, Literal

DEFAULT_OUTRO_SEC = 2.0
HandSide = Literal["left", "right"]


def clamp(value: float, low: float, high: float) -> float:
    """数値を [low, high] の範囲に収める。"""
    return max(low, min(high, value))


def round_coord(value: float) -> float:
    """座標値を小数第4位で丸める。"""
    return round(value, 4)


def compute_duration_sec(gates: list[dict[str, Any]], tunnels: list[dict[str, Any]], outro_sec: float = DEFAULT_OUTRO_SEC, min_duration: float = 0.0) -> float:
    """最終ノーツ・トンネル終端と余韻からステージ総時間を算出する。"""
    ends = [float(g["time"]) for g in gates] + [float(t["end_time"]) for t in tunnels]
    last_end = max(ends) if ends else 0.0
    return round(max(min_duration, last_end + outro_sec), 3)


def _clamp_side_xy(x: float, y: float, width: float) -> tuple[float, float]:
    """画面端からはみ出さない安全余白内にゲート／トンネル中心座標を収める。"""
    margin_x = width * 0.5 + 0.04
    margin_y = 0.17
    return clamp(x, margin_x, 1.0 - margin_x), clamp(y, margin_y, 1.0 - margin_y)


def make_gate(time_sec: float, left_x: float | None = None, left_y: float | None = None, right_x: float | None = None, right_y: float | None = None, width: float = 0.18) -> dict[str, Any]:
    """左右片側または両手同時の正規化ゲート辞書を生成し、左右の重なりも自動補正する。"""
    has_left = left_x is not None and left_y is not None
    has_right = right_x is not None and right_y is not None
    if not has_left and not has_right: raise ValueError("Gate must define at least one hand side.")

    lx, ly = _clamp_side_xy(float(left_x), float(left_y), width) if has_left else (None, None)
    rx, ry = _clamp_side_xy(float(right_x), float(right_y), width) if has_right else (None, None)

    if lx is not None and rx is not None:
        margin_x = width * 0.5 + 0.04
        min_gap = width + 0.04
        if rx - lx < min_gap:
            mid = clamp((lx + rx) * 0.5, margin_x + min_gap * 0.5, 1.0 - margin_x - min_gap * 0.5)
            lx, rx = mid - min_gap * 0.5, mid + min_gap * 0.5

    w_round = round_coord(width)
    left_entry = {"x": round_coord(lx), "y": round_coord(ly), "width": w_round} if lx is not None and ly is not None else None
    right_entry = {"x": round_coord(rx), "y": round_coord(ry), "width": w_round} if rx is not None and ry is not None else None
    return {"time": round(time_sec, 3), "left": left_entry, "right": right_entry}


def make_tunnel(start_time: float, end_time: float, side: HandSide, width: float, waypoints: list[tuple[float, float, float]]) -> dict[str, Any]:
    """正規化済みウェイポイント列 (u, x, y) から連続追従トンネル辞書を生成する。"""
    if end_time <= start_time: raise ValueError("Tunnel end_time must exceed start_time.")
    if len(waypoints) < 2: raise ValueError("Tunnel requires at least 2 waypoints.")

    clamped_path: list[dict[str, float]] = []
    for u, x, y in waypoints:
        cx, cy = _clamp_side_xy(x, y, width)
        point = {"t": round_coord(clamp(u, 0.0, 1.0)), "x": round_coord(cx), "y": round_coord(cy)}
        clamped_path.append(point)
    clamped_path[0]["t"] = 0.0
    clamped_path[-1]["t"] = 1.0

    return {"start_time": round(start_time, 3), "end_time": round(end_time, 3), "side": side, "width": round_coord(width), "path": clamped_path}
