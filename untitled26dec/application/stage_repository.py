"""stages/*.json を動的に探索・検証・読込する Repository パターン実装。"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from untitled26dec.domain.models import (
    COLOR_AMBER,
    COLOR_CRIMSON,
    COLOR_EMERALD,
    CUSTOM_STAGE_ACCENTS,
    DEFAULT_OUTRO_SEC,
    MIN_AUTO_LEAD_IN_SEC,
    MIN_LEAD_TIME_SEC,
    GateSideSpec,
    GateSpec,
    StageData,
    StageMetadata,
    TunnelSpec,
    TunnelWaypoint,
)

DEFAULT_STAGES_DIR = Path(__file__).resolve().parents[2] / "stages"

# 組み込み3ステージの既定設定（表示順, アクセント色, 難易度レベル）
_BUILTIN_DEFAULTS: dict[str, tuple[int, tuple[int, int, int], int]] = {
    "easy": (10, COLOR_EMERALD, 1),
    "normal": (20, COLOR_AMBER, 2),
    "hard": (30, COLOR_CRIMSON, 3),
}


def _parse_accent_color(raw_color: Any, stage_id: str) -> tuple[int, int, int]:
    """RGB 配列または #RRGGBB 文字列を解釈し、未指定時は決定的な既定色を返す。

    Args:
        raw_color: JSON の accent_color 値（RGB 3要素配列または 6桁 HEX 文字列）。
        stage_id: 未指定時のフォールバック色決定に使うステージ ID。
    """
    if isinstance(raw_color, (list, tuple)) and len(raw_color) == 3:
        try:
            r, g, b = (max(0, min(255, int(c))) for c in raw_color)
            return (r, g, b)
        except (TypeError, ValueError):
            pass
    if isinstance(raw_color, str):
        hex_str = raw_color.strip().lstrip("#")
        if len(hex_str) == 6:
            try:
                return (int(hex_str[0:2], 16), int(hex_str[2:4], 16), int(hex_str[4:6], 16))
            except ValueError:
                pass

    if stage_id in _BUILTIN_DEFAULTS:
        return _BUILTIN_DEFAULTS[stage_id][1]
    digest = hashlib.sha256(stage_id.encode("utf-8")).digest()
    return CUSTOM_STAGE_ACCENTS[digest[0] % len(CUSTOM_STAGE_ACCENTS)]


def _parse_gate_side(raw_side: dict[str, Any] | None) -> GateSideSpec | None:
    """片手ぶんのゲート JSON 辞書を GateSideSpec に変換する。"""
    if raw_side is None:
        return None
    return GateSideSpec(
        x=float(raw_side["x"]),
        y=float(raw_side["y"]),
        width=float(raw_side["width"]),
    )


def _format_default_title(stage_id: str) -> str:
    """stage_id から既定の表示タイトル文字列を生成する。"""
    return stage_id.replace("_", " ").replace("-", " ").strip().upper() or "STAGE"


def _format_default_subtitle(gate_count: int, tunnel_count: int) -> str:
    """ノーツ数から既定のサブタイトル表記を生成する。"""
    g_word = "GATE" if gate_count == 1 else "GATES"
    if tunnel_count <= 0:
        return f"{gate_count} {g_word}"
    t_word = "TUNNEL" if tunnel_count == 1 else "TUNNELS"
    return f"{gate_count} {g_word}  ·  {tunnel_count} {t_word}"


def _resolve_metadata(raw: dict[str, Any], path: Path) -> StageMetadata:
    """任意メタデータを優先適用し、省略項目は自動フォールバックして StageMetadata を構築する。"""
    stage_id = str(raw.get("stage_id") or path.stem)
    builtin = _BUILTIN_DEFAULTS.get(stage_id)

    title = str(raw["title"]).strip() if raw.get("title") else _format_default_title(stage_id)
    if "order" in raw and raw["order"] is not None:
        order = int(raw["order"])
    else:
        order = builtin[0] if builtin is not None else 100

    accent = _parse_accent_color(raw.get("accent_color"), stage_id)
    if "difficulty_level" in raw and raw["difficulty_level"] is not None:
        diff_level = max(0, min(5, int(raw["difficulty_level"])))
    else:
        diff_level = builtin[2] if builtin is not None else 0

    gates_raw = raw.get("gates", [])
    tunnels_raw = raw.get("tunnels", [])
    gate_count = len(gates_raw) if isinstance(gates_raw, list) else 0
    tunnel_count = len(tunnels_raw) if isinstance(tunnels_raw, list) else 0
    subtitle = (
        str(raw["subtitle"]).strip()
        if raw.get("subtitle")
        else _format_default_subtitle(gate_count, tunnel_count)
    )

    return StageMetadata(
        stage_id=stage_id,
        title=title,
        subtitle=subtitle,
        order=order,
        accent_color=accent,
        difficulty_level=diff_level,
        gate_count=gate_count,
        tunnel_count=tunnel_count,
        path=path,
    )


def _parse_gates(raw: dict[str, Any]) -> list[GateSpec]:
    """JSON 内の gates 配列を GateSpec リストに変換する。"""
    return [
        GateSpec(
            index=idx,
            time_sec=float(item["time"]),
            left=_parse_gate_side(item.get("left")),
            right=_parse_gate_side(item.get("right")),
        )
        for idx, item in enumerate(raw.get("gates", []))
    ]


def _parse_tunnels(raw: dict[str, Any], path: Path) -> list[TunnelSpec]:
    """JSON 内の tunnels 配列を検証しつつ TunnelSpec リストに変換する。"""
    tunnels: list[TunnelSpec] = []
    for idx, item in enumerate(raw.get("tunnels", [])):
        raw_path = item["path"]
        if not isinstance(raw_path, list) or len(raw_path) < 2:
            raise ValueError(f"Tunnel {idx} in {path.name} requires at least 2 path points.")
        waypoints = [
            TunnelWaypoint(t=float(wp["t"]), x=float(wp["x"]), y=float(wp["y"]))
            for wp in raw_path
        ]
        tunnels.append(
            TunnelSpec(
                index=idx,
                start_time=float(item["start_time"]),
                end_time=float(item["end_time"]),
                side="left" if str(item["side"]).lower() == "left" else "right",
                width=float(item["width"]),
                path=waypoints,
            )
        )
    return tunnels


def _resolve_lead_in(
    raw: dict[str, Any], gates: list[GateSpec], tunnels: list[TunnelSpec]
) -> tuple[float, float]:
    """開始前オフセット（シフト秒数）と実効リードイン秒数を決定する。

    Args:
        raw: 読み込んだステージ JSON のルート辞書（lead_in_sec / offset_sec を参照）。
        gates: シフト前のゲート仕様リスト。
        tunnels: シフト前のトンネル仕様リスト。
    """
    note_starts = [g.time_sec for g in gates] + [t.start_time for t in tunnels]
    earliest_note = min(note_starts) if note_starts else 0.0

    explicit_raw = raw.get("lead_in_sec")
    if explicit_raw is None:
        explicit_raw = raw.get("offset_sec")

    if explicit_raw is not None:
        shift_sec = max(0.0, float(explicit_raw))
        effective = shift_sec if shift_sec > 0.0 else (earliest_note if note_starts else 0.0)
        return shift_sec, effective

    # 未指定時でも開始直後に避けられないノーツが来ないよう最低 2.0s を確保
    if note_starts and earliest_note < MIN_AUTO_LEAD_IN_SEC:
        return MIN_AUTO_LEAD_IN_SEC - earliest_note, MIN_AUTO_LEAD_IN_SEC
    return 0.0, (earliest_note if note_starts else MIN_AUTO_LEAD_IN_SEC)


def _shift_notes(
    gates: list[GateSpec], tunnels: list[TunnelSpec], shift_sec: float
) -> tuple[list[GateSpec], list[TunnelSpec]]:
    """指定秒数ぶん全ゲートとトンネルの時刻を後ろへずらす。

    Args:
        gates: 時刻シフト前のゲート仕様リスト。
        tunnels: 時刻シフト前のトンネル仕様リスト。
        shift_sec: 全ノーツへ加算する準備オフセット秒数。
    """
    if shift_sec <= 0.0:
        return gates, tunnels
    shifted_gates = [
        GateSpec(index=g.index, time_sec=round(g.time_sec + shift_sec, 4), left=g.left, right=g.right)
        for g in gates
    ]
    shifted_tunnels = [
        TunnelSpec(
            index=t.index,
            start_time=round(t.start_time + shift_sec, 4),
            end_time=round(t.end_time + shift_sec, 4),
            side=t.side,
            width=t.width,
            path=t.path,
        )
        for t in tunnels
    ]
    return shifted_gates, shifted_tunnels


def _resolve_duration(
    raw: dict[str, Any],
    gates: list[GateSpec],
    tunnels: list[TunnelSpec],
    shift_sec: float,
    effective_lead_in: float,
) -> float:
    """明示 duration_sec または最終ノーツ終端＋余韻からステージ総時間を算出する。

    Args:
        raw: 読み込んだステージ JSON のルート辞書。
        gates: シフト適用後のゲート仕様リスト。
        tunnels: シフト適用後のトンネル仕様リスト。
        shift_sec: 適用されたリードインシフト秒数。
        effective_lead_in: ノーツが空の場合の基準となる実効リードイン秒数。
    """
    note_ends = [g.time_sec for g in gates] + [t.end_time for t in tunnels]
    last_note_end = max(note_ends) if note_ends else effective_lead_in

    if "duration_sec" in raw and raw["duration_sec"] is not None:
        raw_dur = float(raw["duration_sec"])
        if raw_dur <= 0.0:
            raise ValueError(f"Stage duration_sec must be positive: {raw_dur}")
        if shift_sec > 0.0 and raw_dur < last_note_end + 0.5:
            return round(max(raw_dur + shift_sec, last_note_end + DEFAULT_OUTRO_SEC), 3)
        return round(raw_dur, 3)

    return round(max(DEFAULT_OUTRO_SEC, last_note_end + DEFAULT_OUTRO_SEC), 3)


class StageRepository:
    """指定ディレクトリ内のステージ JSON を動的に検出・検証・読込するリポジトリ。"""

    def __init__(self, stages_dir: Path | None = None) -> None:
        """リポジトリを初期化する。

        Args:
            stages_dir: ステージ JSON を探索するディレクトリ（省略時は既定の stages/）。
        """
        self.stages_dir: Path = stages_dir if stages_dir is not None else DEFAULT_STAGES_DIR

    def list_stages(self) -> list[StageMetadata]:
        """stages/*.json をスキャンし、(order, stage_id) 順で有効なステージ一覧を返す。"""
        if not self.stages_dir.exists():
            return []

        discovered: list[StageMetadata] = []
        seen_ids: set[str] = set()
        for path in sorted(self.stages_dir.glob("*.json")):
            meta = self._try_read_metadata(path)
            if meta is None or meta.stage_id in seen_ids:
                continue
            seen_ids.add(meta.stage_id)
            discovered.append(meta)

        discovered.sort(key=lambda item: (item.order, item.stage_id))
        return discovered

    def _try_read_metadata(self, path: Path) -> StageMetadata | None:
        """1件のステージ JSON を検証付きで読み込み、破損ファイルは警告を出して無視する。"""
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("Stage JSON root must be an object.")
            parsed = self._parse_stage_data(raw, path)
            meta = _resolve_metadata(raw, path)
            return StageMetadata(
                stage_id=meta.stage_id,
                title=meta.title,
                subtitle=meta.subtitle,
                order=meta.order,
                accent_color=meta.accent_color,
                difficulty_level=meta.difficulty_level,
                gate_count=meta.gate_count,
                tunnel_count=meta.tunnel_count,
                duration_sec=parsed.duration_sec,
                path=meta.path,
            )
        except Exception as exc:
            print(f"[Warning] Skipping invalid stage file '{path.name}': {exc}", file=sys.stderr)
            return None

    def load(self, stage_id: str) -> StageData:
        """stage_id またはファイル名（拡張子なし）からステージデータを読み込む。

        Args:
            stage_id: 読み込むステージの識別子または JSON ファイルの拡張子なし名称。
        """
        direct_path = self.stages_dir / f"{stage_id}.json"
        if direct_path.exists():
            raw = json.loads(direct_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError(f"Stage JSON root must be an object: {direct_path}")
            return self._parse_stage_data(raw, direct_path)

        # ファイル名と内部 stage_id が異なるケースに備えて全 JSON を探索
        if self.stages_dir.exists():
            for path in sorted(self.stages_dir.glob("*.json")):
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if isinstance(raw, dict) and str(raw.get("stage_id", path.stem)) == stage_id:
                    return self._parse_stage_data(raw, path)

        raise FileNotFoundError(
            f"Stage file not found: {direct_path}. Run `uv run python generate_stages.py` first."
        )

    def _parse_stage_data(self, raw: dict[str, Any], path: Path) -> StageData:
        """ステージ JSON 辞書を検証し、リードイン・総時間を適用した StageData を返す。"""
        meta = _resolve_metadata(raw, path)
        raw_gates = _parse_gates(raw)
        raw_tunnels = _parse_tunnels(raw, path)
        shift_sec, effective_lead_in = _resolve_lead_in(raw, raw_gates, raw_tunnels)
        gates, tunnels = _shift_notes(raw_gates, raw_tunnels, shift_sec)
        duration_sec = _resolve_duration(raw, gates, tunnels, shift_sec, effective_lead_in)
        lead_time = max(MIN_LEAD_TIME_SEC, float(raw.get("lead_time_sec", 2.0)))

        return StageData(
            stage_id=meta.stage_id,
            duration_sec=duration_sec,
            lead_time_sec=lead_time,
            gates=gates,
            tunnels=tunnels,
            title=meta.title,
            order=meta.order,
            accent_color=meta.accent_color,
            difficulty_level=meta.difficulty_level,
            lead_in_sec=round(effective_lead_in, 4),
        )
