"""ステージ JSON の任意メタデータ解決およびアクセント色パーサ。"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from untitled26dec.domain.constants import COLOR_AMBER, COLOR_CRIMSON, COLOR_EMERALD, CUSTOM_STAGE_ACCENTS
from untitled26dec.domain.models.stage_metadata import StageMetadata

_BUILTIN_DEFAULTS: dict[str, tuple[int, tuple[int, int, int], int]] = {
    "easy": (10, COLOR_EMERALD, 1),
    "normal": (20, COLOR_AMBER, 2),
    "hard": (30, COLOR_CRIMSON, 3),
}


def _parse_accent_color(raw_color: Any, stage_id: str) -> tuple[int, int, int]:
    """RGB 配列または #RRGGBB 文字列を解釈し、未指定時は決定的な既定色を返す。"""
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

    if stage_id in _BUILTIN_DEFAULTS: return _BUILTIN_DEFAULTS[stage_id][1]
    digest = hashlib.sha256(stage_id.encode("utf-8")).digest()
    return CUSTOM_STAGE_ACCENTS[digest[0] % len(CUSTOM_STAGE_ACCENTS)]


def _format_default_title(stage_id: str) -> str:
    """stage_id から既定の表示タイトル文字列を生成する。"""
    return stage_id.replace("_", " ").replace("-", " ").strip().upper() or "STAGE"


def _format_default_subtitle(gate_count: int, tunnel_count: int) -> str:
    """ノーツ数から既定のサブタイトル表記を生成する。"""
    g_word = "GATE" if gate_count == 1 else "GATES"
    if tunnel_count <= 0: return f"{gate_count} {g_word}"
    t_word = "TUNNEL" if tunnel_count == 1 else "TUNNELS"
    return f"{gate_count} {g_word}  ·  {tunnel_count} {t_word}"


def _resolve_metadata(raw: dict[str, Any], path: Path) -> StageMetadata:
    """任意メタデータを優先適用し、省略項目は自動フォールバックして StageMetadata を構築する。"""
    stage_id = str(raw.get("stage_id") or path.stem)
    builtin = _BUILTIN_DEFAULTS.get(stage_id)

    title = str(raw["title"]).strip() if raw.get("title") else _format_default_title(stage_id)
    if "order" in raw and raw["order"] is not None: order = int(raw["order"])
    else: order = builtin[0] if builtin is not None else 100

    accent = _parse_accent_color(raw.get("accent_color"), stage_id)
    if "difficulty_level" in raw and raw["difficulty_level"] is not None: diff_level = max(0, min(5, int(raw["difficulty_level"])))
    else: diff_level = builtin[2] if builtin is not None else 0

    gates_raw = raw.get("gates", [])
    tunnels_raw = raw.get("tunnels", [])
    gate_count = len(gates_raw) if isinstance(gates_raw, list) else 0
    tunnel_count = len(tunnels_raw) if isinstance(tunnels_raw, list) else 0
    subtitle = str(raw["subtitle"]).strip() if raw.get("subtitle") else _format_default_subtitle(gate_count, tunnel_count)

    return StageMetadata(stage_id, title, subtitle, order, accent, diff_level, gate_count, tunnel_count, 0.0, path)
