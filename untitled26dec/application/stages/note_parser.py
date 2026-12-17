"""ステージ JSON のゲート・トンネル解析、リードイン補正、総時間算出ヘルパー。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from untitled26dec.domain.constants import DEFAULT_OUTRO_SEC, MIN_AUTO_LEAD_IN_SEC
from untitled26dec.domain.models.gate_side_spec import GateSideSpec
from untitled26dec.domain.models.gate_spec import GateSpec
from untitled26dec.domain.models.tunnel_spec import TunnelSpec
from untitled26dec.domain.models.tunnel_waypoint import TunnelWaypoint


def _parse_gate_side(raw_side: dict[str, Any] | None) -> GateSideSpec | None:
    """片手ぶんのゲート JSON 辞書を GateSideSpec に変換する。"""
    if raw_side is None: return None
    return GateSideSpec(float(raw_side["x"]), float(raw_side["y"]), float(raw_side["width"]))


def _parse_gates(raw: dict[str, Any]) -> list[GateSpec]:
    """JSON 内の gates 配列を GateSpec リストに変換する。"""
    gates: list[GateSpec] = []
    for idx, item in enumerate(raw.get("gates", [])):
        left = _parse_gate_side(item.get("left"))
        right = _parse_gate_side(item.get("right"))
        gates.append(GateSpec(idx, float(item["time"]), left, right))
    return gates


def _parse_tunnels(raw: dict[str, Any], path: Path) -> list[TunnelSpec]:
    """JSON 内の tunnels 配列を検証しつつ TunnelSpec リストに変換する。"""
    tunnels: list[TunnelSpec] = []
    for idx, item in enumerate(raw.get("tunnels", [])):
        raw_path = item["path"]
        if not isinstance(raw_path, list) or len(raw_path) < 2: raise ValueError(f"Tunnel {idx} in {path.name} requires at least 2 path points.")
        waypoints = [TunnelWaypoint(float(wp["t"]), float(wp["x"]), float(wp["y"])) for wp in raw_path]
        side = "left" if str(item["side"]).lower() == "left" else "right"
        spec = TunnelSpec(idx, float(item["start_time"]), float(item["end_time"]), side, float(item["width"]), waypoints)
        tunnels.append(spec)
    return tunnels


def _resolve_lead_in(raw: dict[str, Any], gates: list[GateSpec], tunnels: list[TunnelSpec]) -> tuple[float, float]:
    """開始前オフセット（シフト秒数）と実効リードイン秒数を決定する。"""
    note_starts = [g.time_sec for g in gates] + [t.start_time for t in tunnels]
    earliest_note = min(note_starts) if note_starts else 0.0

    explicit_raw = raw.get("lead_in_sec")
    if explicit_raw is None: explicit_raw = raw.get("offset_sec")

    if explicit_raw is not None:
        shift_sec = max(0.0, float(explicit_raw))
        effective = shift_sec if shift_sec > 0.0 else (earliest_note if note_starts else 0.0)
        return shift_sec, effective

    if note_starts and earliest_note < MIN_AUTO_LEAD_IN_SEC: return MIN_AUTO_LEAD_IN_SEC - earliest_note, MIN_AUTO_LEAD_IN_SEC
    return 0.0, (earliest_note if note_starts else MIN_AUTO_LEAD_IN_SEC)


def _shift_notes(gates: list[GateSpec], tunnels: list[TunnelSpec], shift_sec: float) -> tuple[list[GateSpec], list[TunnelSpec]]:
    """指定秒数ぶん全ゲートとトンネルの時刻を後ろへずらす。"""
    if shift_sec <= 0.0: return gates, tunnels
    shifted_gates = [GateSpec(g.index, round(g.time_sec + shift_sec, 4), g.left, g.right) for g in gates]
    shifted_tunnels = [TunnelSpec(t.index, round(t.start_time + shift_sec, 4), round(t.end_time + shift_sec, 4), t.side, t.width, t.path) for t in tunnels]
    return shifted_gates, shifted_tunnels


def _resolve_duration(raw: dict[str, Any], gates: list[GateSpec], tunnels: list[TunnelSpec], shift_sec: float, effective_lead_in: float) -> float:
    """明示 duration_sec または最終ノーツ終端＋余韻からステージ総時間を算出する。"""
    note_ends = [g.time_sec for g in gates] + [t.end_time for t in tunnels]
    last_note_end = max(note_ends) if note_ends else effective_lead_in

    if "duration_sec" in raw and raw["duration_sec"] is not None:
        raw_dur = float(raw["duration_sec"])
        if raw_dur <= 0.0: raise ValueError(f"Stage duration_sec must be positive: {raw_dur}")
        if shift_sec > 0.0 and raw_dur < last_note_end + 0.5: return round(max(raw_dur + shift_sec, last_note_end + DEFAULT_OUTRO_SEC), 3)
        return round(raw_dur, 3)

    return round(max(DEFAULT_OUTRO_SEC, last_note_end + DEFAULT_OUTRO_SEC), 3)
