"""stages/*.json を動的に探索・検証・読込する Repository パターン実装。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from untitled26dec.application.stages.metadata_parser import _BUILTIN_DEFAULTS, _parse_accent_color, _resolve_metadata
from untitled26dec.application.stages.note_parser import (
    _parse_gates, _parse_tunnels, _resolve_duration, _resolve_lead_in, _shift_notes,
)
from untitled26dec.domain.constants import MIN_LEAD_TIME_SEC
from untitled26dec.domain.models.stage_data import StageData
from untitled26dec.domain.models.stage_metadata import StageMetadata

DEFAULT_STAGES_DIR = Path(__file__).resolve().parents[2] / "stages"


class StageRepository:
    """指定ディレクトリ内のステージ JSON を動的に検出・検証・読込するリポジトリ。"""

    def __init__(self, stages_dir: Path | None = None) -> None:
        self.stages_dir: Path = stages_dir if stages_dir is not None else DEFAULT_STAGES_DIR

    def list_stages(self) -> list[StageMetadata]:
        """stages/*.json をスキャンし、(order, stage_id) 順で有効なステージ一覧を返す。"""
        if not self.stages_dir.exists(): return []

        discovered: list[StageMetadata] = []
        seen_ids: set[str] = set()
        for path in sorted(self.stages_dir.glob("*.json")):
            meta = self._try_read_metadata(path)
            if meta is None or meta.stage_id in seen_ids: continue
            seen_ids.add(meta.stage_id)
            discovered.append(meta)

        discovered.sort(key=lambda item: (item.order, item.stage_id))
        return discovered

    def _try_read_metadata(self, path: Path) -> StageMetadata | None:
        """1件のステージ JSON を検証付きで読み込み、破損ファイルは警告を出して無視する。"""
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict): raise ValueError("Stage JSON root must be an object.")
            parsed = self._parse_stage_data(raw, path)
            meta = _resolve_metadata(raw, path)
            return StageMetadata(meta.stage_id, meta.title, meta.subtitle, meta.order, meta.accent_color, meta.difficulty_level, meta.gate_count, meta.tunnel_count, parsed.duration_sec, meta.path)
        except Exception as exc:
            print(f"[Warning] Skipping invalid stage file '{path.name}': {exc}", file=sys.stderr)
            return None

    def load(self, stage_id: str) -> StageData:
        """stage_id またはファイル名（拡張子なし）からステージデータを読み込む。"""
        direct_path = self.stages_dir / f"{stage_id}.json"
        if direct_path.exists():
            raw = json.loads(direct_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict): raise ValueError(f"Stage JSON root must be an object: {direct_path}")
            return self._parse_stage_data(raw, direct_path)

        if self.stages_dir.exists():
            for path in sorted(self.stages_dir.glob("*.json")):
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if isinstance(raw, dict) and str(raw.get("stage_id", path.stem)) == stage_id: return self._parse_stage_data(raw, path)

        raise FileNotFoundError(f"Stage file not found: {direct_path}. Run `uv run python generate_stages.py` first.")

    def _parse_stage_data(self, raw: dict[str, Any], path: Path) -> StageData:
        """ステージ JSON 辞書を検証し、リードイン・総時間を適用した StageData を返す。"""
        meta = _resolve_metadata(raw, path)
        raw_gates = _parse_gates(raw)
        raw_tunnels = _parse_tunnels(raw, path)
        shift_sec, effective_lead_in = _resolve_lead_in(raw, raw_gates, raw_tunnels)
        gates, tunnels = _shift_notes(raw_gates, raw_tunnels, shift_sec)
        duration_sec = _resolve_duration(raw, gates, tunnels, shift_sec, effective_lead_in)
        lead_time = max(MIN_LEAD_TIME_SEC, float(raw.get("lead_time_sec", 2.0)))
        lead_in_round = round(effective_lead_in, 4)
        return StageData(meta.stage_id, duration_sec, lead_time, gates, tunnels, meta.title, meta.order, meta.accent_color, meta.difficulty_level, lead_in_round)


__all__ = ["DEFAULT_STAGES_DIR", "_BUILTIN_DEFAULTS", "_parse_accent_color", "StageRepository"]
