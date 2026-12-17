"""Untitled26Dec のエントリーポイント（依存性組み立て・起動・互換ファサード）。"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.application.stage_repository import DEFAULT_STAGES_DIR, StageRepository
from untitled26dec.domain.events import JudgeEvent, StateChangedEvent
from untitled26dec.domain.models import (
    COLOR_AMBER, COLOR_BG_DARK, COLOR_CRIMSON, COLOR_DIM, COLOR_EMERALD, COLOR_LEFT_CYAN,
    COLOR_PANEL_BG, COLOR_PANEL_BG_HOVER, COLOR_PANEL_BORDER, COLOR_RIGHT_MAGENTA,
    COLOR_TEXT_MUTED, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY, COLOR_WHITE,
    MIN_LEAD_TIME_SEC, STAGE_ORDER, FingerState, GameState, GateRuntime, GateSideRuntime,
    GateSideSpec, GateSpec, HandDebugInfo, HandSide, JudgeKind, ParticleEffect, RippleEffect,
    StageData, StageMetadata, TunnelLiveZone, TunnelRuntime, TunnelSpec, TunnelWaypoint,
    UIButtonSpec, blend_rgb, catmull_rom, clamp,
)
from untitled26dec.infrastructure.hand_tracker import (
    DEFAULT_MODEL_PATH as MODEL_PATH, MODEL_URL, CameraStream, FrameSource, HandTracker,
    NetworkCameraStream, center_crop_cover, ensure_hand_landmarker_model, open_camera,
)
from untitled26dec.presentation.app_loop import (
    poll_camera_and_track as _poll_camera_and_track,
    prepare_bg_rgb as _prepare_bg_rgb,
    process_pygame_events as _process_pygame_events,
    run_game_loop as _run_game_loop,
    step_engine_and_render as _step_engine_and_render,
)
from untitled26dec.presentation.renderer import SlalomRenderer
from untitled26dec.presentation.states import (
    MenuState, PlayingState, ResultState, ScreenState,
    get_buttons_for_state, get_screen_state, handle_ui_action,
)
from untitled26dec.presentation.widgets import HoverUIController

BASE_DIR = Path(__file__).resolve().parent
STAGES_DIR = DEFAULT_STAGES_DIR


def load_stage(stage_id: str) -> StageData:
    """StageRepository(STAGES_DIR) へ委譲する後方互換ファサード関数。"""
    return StageRepository(STAGES_DIR).load(stage_id)


def parse_args() -> argparse.Namespace:
    """起動時のコマンドライン引数を解析して設定 Namespace を返す。"""
    parser = argparse.ArgumentParser(description="Untitled26Dec: Audio-less dual-index-finger slalom rhythm game.")
    parser.add_argument("--stage", default=None, help="Initial selected stage ID (from stages/*.json).")
    parser.add_argument("--camera", type=str, default="0", help="Webcam index (e.g. 0) or bridge URL.")
    parser.add_argument("--network-cam", action="store_true", help="Use local network camera bridge.")
    parser.add_argument("--network-url", type=str, default="http://localhost:8765", help="Bridge URL.")
    parser.add_argument("--width", type=int, default=1280, help="Initial window width (default: 1280).")
    parser.add_argument("--height", type=int, default=720, help="Initial window height (default: 720).")
    return parser.parse_args()


def _init_engine_and_stages(args: argparse.Namespace, repository: StageRepository) -> tuple[SlalomGameEngine, list[StageMetadata]] | None:
    """利用可能なステージ一覧をスキャンし、ゲームエンジンを初期化する。"""
    stages = repository.list_stages()
    if not stages:
        print(f"[Error] No valid stage JSON files found in '{STAGES_DIR}'. Run `uv run python generate_stages.py` first.", file=sys.stderr)
        return None
    stage_ids = [s.stage_id for s in stages]
    initial_stage = args.stage or ("normal" if "normal" in stage_ids else stage_ids[0])
    try:
        engine = SlalomGameEngine(initial_stage, "menu", repository)
    except Exception as exc:
        print(f"[Error] Failed to load stage '{initial_stage}': {exc}", file=sys.stderr)
        return None
    return engine, stages


def _open_camera_source(args: argparse.Namespace) -> FrameSource | None:
    """CLI 引数に応じて物理 Web カメラまたはネットワークカメラブリッジへ接続する。"""
    camera_source: str = args.camera
    if args.network_cam and not camera_source.startswith(("http://", "https://")): camera_source = args.network_url
    camera = open_camera(camera_source, args.width, args.height)
    if camera is None:
        if camera_source.startswith(("http://", "https://")): print(f"[Error] Could not connect to network camera bridge at '{camera_source}'. Start the bridge server first with: no_camera_install.bat (or uv run python camera_bridge.py)", file=sys.stderr)
        else: print(f"[Error] Could not open webcam (device index {camera_source}). Please connect a camera, verify permissions, or use --network-cam.", file=sys.stderr)
    return camera


def main() -> int:
    """依存コンポーネントを組み立て、Untitled26Dec を起動・終了クリーンアップする。"""
    args = parse_args()
    repository = StageRepository(STAGES_DIR)
    init_res = _init_engine_and_stages(args, repository)
    if init_res is None: return 1
    engine, stages = init_res

    camera = _open_camera_source(args)
    if camera is None: return 1

    try:
        tracker = HandTracker(model_path=MODEL_PATH)
    except Exception as exc:
        camera.close()
        print(f"[Error] Failed to initialize MediaPipe hand tracker: {exc}", file=sys.stderr)
        return 1

    pygame.init()
    try:
        screen = pygame.display.set_mode((max(640, args.width), max(360, args.height)), pygame.RESIZABLE)
        pygame.display.set_caption("Untitled26Dec")
        return _run_game_loop(screen, camera, tracker, engine, repository, stages)
    except KeyboardInterrupt:
        return 0
    except pygame.error as exc:
        print(f"[Error] Pygame display/rendering error: {exc}", file=sys.stderr)
        return 1
    finally:
        tracker.close()
        camera.close()
        pygame.quit()


__all__ = [
    "BASE_DIR", "STAGES_DIR", "MODEL_PATH", "MODEL_URL", "STAGE_ORDER", "MIN_LEAD_TIME_SEC",
    "COLOR_BG_DARK", "COLOR_PANEL_BG", "COLOR_PANEL_BG_HOVER", "COLOR_PANEL_BORDER",
    "COLOR_TEXT_PRIMARY", "COLOR_TEXT_SECONDARY", "COLOR_TEXT_MUTED",
    "COLOR_LEFT_CYAN", "COLOR_RIGHT_MAGENTA", "COLOR_EMERALD", "COLOR_AMBER",
    "COLOR_CRIMSON", "COLOR_WHITE", "COLOR_DIM",
    "JudgeKind", "TunnelLiveZone", "HandSide", "GameState",
    "GateSideSpec", "GateSpec", "TunnelWaypoint", "TunnelSpec", "StageMetadata", "StageData",
    "FingerState", "HandDebugInfo", "GateSideRuntime", "GateRuntime", "TunnelRuntime",
    "RippleEffect", "ParticleEffect", "UIButtonSpec", "JudgeEvent", "StateChangedEvent",
    "clamp", "catmull_rom", "blend_rgb", "center_crop_cover", "ensure_hand_landmarker_model",
    "CameraStream", "FrameSource", "NetworkCameraStream", "open_camera", "HandTracker",
    "StageRepository", "SlalomGameEngine", "HoverUIController",
    "ScreenState", "MenuState", "PlayingState", "ResultState",
    "get_screen_state", "get_buttons_for_state", "handle_ui_action",
    "SlalomRenderer", "load_stage", "parse_args", "main",
]

if __name__ == "__main__": raise SystemExit(main())
