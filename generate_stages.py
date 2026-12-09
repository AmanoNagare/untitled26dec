"""組み込み3ステージ（EASY / NORMAL / HARD）の JSON ファイルを書き出す CLI。"""

from __future__ import annotations

import json
from pathlib import Path

from untitled26dec.application.stage_presets import (
    DEFAULT_OUTRO_SEC,
    HandSide,
    clamp,
    compute_duration_sec,
    generate_easy,
    generate_hard,
    generate_normal,
    make_gate,
    make_tunnel,
    round_coord,
)

STAGES_DIR = Path(__file__).resolve().parent / "stages"


def main() -> None:
    """easy.json / normal.json / hard.json を stages/ ディレクトリへ生成・保存する。"""
    STAGES_DIR.mkdir(parents=True, exist_ok=True)
    stages = {
        "easy.json": generate_easy(),
        "normal.json": generate_normal(),
        "hard.json": generate_hard(),
    }

    for filename, data in stages.items():
        out_path = STAGES_DIR / filename
        out_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(
            f"Generated {out_path.name}: {len(data['gates'])} gates, "
            f"{len(data['tunnels'])} tunnels, lead={data['lead_time_sec']}s, "
            f"duration={data['duration_sec']}s"
        )


__all__ = [
    "STAGES_DIR",
    "DEFAULT_OUTRO_SEC",
    "HandSide",
    "clamp",
    "round_coord",
    "compute_duration_sec",
    "make_gate",
    "make_tunnel",
    "generate_easy",
    "generate_normal",
    "generate_hard",
    "main",
]


if __name__ == "__main__":
    main()
