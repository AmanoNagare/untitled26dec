"""Untitled26Dec のエントリーポイント（依存性組み立て・メインループ・F3 デバッグ切替・互換ファサード）。"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import cv2
import numpy as np
import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.application.stage_repository import DEFAULT_STAGES_DIR, StageRepository
from untitled26dec.domain.events import JudgeEvent, StateChangedEvent
from untitled26dec.domain.models import (
    COLOR_AMBER,
    COLOR_BG_DARK,
    COLOR_CRIMSON,
    COLOR_DIM,
    COLOR_EMERALD,
    COLOR_LEFT_CYAN,
    COLOR_PANEL_BG,
    COLOR_PANEL_BG_HOVER,
    COLOR_PANEL_BORDER,
    COLOR_RIGHT_MAGENTA,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    COLOR_WHITE,
    MIN_LEAD_TIME_SEC,
    STAGE_ORDER,
    FingerState,
    GameState,
    GateRuntime,
    GateSideRuntime,
    GateSideSpec,
    GateSpec,
    HandDebugInfo,
    HandSide,
    JudgeKind,
    ParticleEffect,
    RippleEffect,
    StageData,
    StageMetadata,
    TunnelLiveZone,
    TunnelRuntime,
    TunnelSpec,
    TunnelWaypoint,
    UIButtonSpec,
    blend_rgb,
    catmull_rom,
    clamp,
)
from untitled26dec.infrastructure.hand_tracker import (
    DEFAULT_MODEL_PATH as MODEL_PATH,
    MODEL_URL,
    CameraStream,
    FrameSource,
    HandTracker,
    NetworkCameraStream,
    center_crop_cover,
    ensure_hand_landmarker_model,
    open_camera,
)
from untitled26dec.presentation.renderer import SlalomRenderer
from untitled26dec.presentation.states import (
    MenuState,
    PlayingState,
    ResultState,
    ScreenState,
    get_buttons_for_state,
    get_screen_state,
    handle_ui_action,
)
from untitled26dec.presentation.widgets import HoverUIController

BASE_DIR = Path(__file__).resolve().parent
STAGES_DIR = DEFAULT_STAGES_DIR


def load_stage(stage_id: str) -> StageData:
    """StageRepository(STAGES_DIR) へ委譲する後方互換ファサード関数。

    Args:
        stage_id: 読み込むステージの識別子（例: "easy", "normal", "hard"）。
    """
    return StageRepository(STAGES_DIR).load(stage_id)


def parse_args() -> argparse.Namespace:
    """起動時のコマンドライン引数を解析して設定 Namespace を返す。"""
    parser = argparse.ArgumentParser(
        description="Untitled26Dec: Audio-less dual-index-finger slalom rhythm game."
    )
    parser.add_argument("--stage", default=None, help="Initial selected stage ID (from stages/*.json).")
    parser.add_argument("--camera", type=str, default="0", help="Webcam index (e.g. 0) or bridge URL.")
    parser.add_argument("--network-cam", action="store_true", help="Use local network camera bridge.")
    parser.add_argument("--network-url", type=str, default="http://localhost:8765", help="Bridge URL.")
    parser.add_argument("--width", type=int, default=1280, help="Initial window width (default: 1280).")
    parser.add_argument("--height", type=int, default=720, help="Initial window height (default: 720).")
    return parser.parse_args()


def _init_engine_and_stages(
    args: argparse.Namespace, repository: StageRepository
) -> tuple[SlalomGameEngine, list[StageMetadata]] | None:
    """利用可能なステージ一覧をスキャンし、ゲームエンジンを初期化する。

    Args:
        args: parse_args() が返した起動オプション（--stage 等を参照）。
        repository: stages/*.json を読み込む StageRepository インスタンス。
    """
    stages = repository.list_stages()
    if not stages:
        print(
            f"[Error] No valid stage JSON files found in '{STAGES_DIR}'. "
            "Run `uv run python generate_stages.py` first.",
            file=sys.stderr,
        )
        return None

    stage_ids = [s.stage_id for s in stages]
    initial_stage = args.stage or ("normal" if "normal" in stage_ids else stage_ids[0])
    try:
        engine = SlalomGameEngine(initial_stage_id=initial_stage, initial_state="menu", repository=repository)
    except Exception as exc:
        print(f"[Error] Failed to load stage '{initial_stage}': {exc}", file=sys.stderr)
        return None
    return engine, stages


def _open_camera_source(args: argparse.Namespace) -> FrameSource | None:
    """CLI 引数に応じて物理 Web カメラまたはネットワークカメラブリッジへ接続する。

    Args:
        args: parse_args() が返した起動オプション（--camera / --network-cam 等）。
    """
    camera_source: str = args.camera
    if args.network_cam and not camera_source.startswith(("http://", "https://")):
        camera_source = args.network_url

    camera = open_camera(camera_source, args.width, args.height)
    if camera is None:
        if camera_source.startswith(("http://", "https://")):
            print(
                f"[Error] Could not connect to network camera bridge at '{camera_source}'. "
                "Start the bridge server first with: no_camera_install.bat (or uv run python camera_bridge.py)",
                file=sys.stderr,
            )
        else:
            print(
                f"[Error] Could not open webcam (device index {camera_source}). "
                "Please connect a camera, verify permissions, or use --network-cam.",
                file=sys.stderr,
            )
    return camera


def _process_pygame_events(
    screen: pygame.Surface,
    engine: SlalomGameEngine,
    hover_ui: HoverUIController,
    stages: list[StageMetadata],
    buttons: list[UIButtonSpec],
    now_perf: float,
    debug_mode: bool,
) -> tuple[bool, pygame.Surface, list[UIButtonSpec], bool]:
    """Pygame の終了・リサイズ・クリック・キー入力（F3 デバッグ切替含む）を処理する。

    Args:
        screen: 現在のウィンドウ Surface（リサイズ時に再生成される）。
        engine: 画面状態とステージ操作を受け取るゲームエンジン。
        hover_ui: ボタン当たり判定とクールダウン管理を行うコントローラ。
        stages: 数字キー選択や再描画に用いる有効ステージ一覧。
        buttons: 現在画面に表示中のボタン仕様リスト。
        now_perf: 単調増加の現在時刻（秒）。
        debug_mode: 現在の F3 MediaPipe デバッグ表示の ON/OFF 状態。
    """
    win_w, win_h = screen.get_size()
    screen_state = get_screen_state(engine.state)

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            return False, screen, buttons, debug_mode
        if event.type == pygame.VIDEORESIZE:
            screen = pygame.display.set_mode((max(640, event.w), max(360, event.h)), pygame.RESIZABLE)
            win_w, win_h = screen.get_size()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hit = hover_ui.hit_test(buttons, event.pos[0] / max(1, win_w), event.pos[1] / max(1, win_h))
            if hit is not None:
                screen_state.handle_action(hit, engine, hover_ui, now_perf)
                screen_state = get_screen_state(engine.state)
                buttons = screen_state.get_buttons(engine, stages)
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F3:
                debug_mode = not debug_mode
                continue
            if not screen_state.handle_keydown(event.key, engine, hover_ui, stages, now_perf):
                return False, screen, buttons, debug_mode
            screen_state = get_screen_state(engine.state)
            buttons = screen_state.get_buttons(engine, stages)
    return True, screen, buttons, debug_mode


def _prepare_bg_rgb(cropped_bgr: np.ndarray) -> np.ndarray:
    """背景描画用に幅 960px 以下へ縮小した連続メモリの RGB 画像を返す。

    Args:
        cropped_bgr: 鏡像反転・アスペクト比調整済みの BGR 画像配列。
    """
    bg_h, bg_w = cropped_bgr.shape[:2]
    if bg_w > 960:
        scale = 960 / bg_w
        bg_bgr = cv2.resize(cropped_bgr, (960, max(1, int(round(bg_h * scale)))), interpolation=cv2.INTER_LINEAR)
    else:
        bg_bgr = cropped_bgr
    return np.ascontiguousarray(cv2.cvtColor(bg_bgr, cv2.COLOR_BGR2RGB))


def _step_engine_and_render(
    screen: pygame.Surface,
    renderer: SlalomRenderer,
    hover_ui: HoverUIController,
    engine: SlalomGameEngine,
    stages: list[StageMetadata],
    cached_cam_rgb: np.ndarray | None,
    fingers: dict[HandSide, FingerState],
    now_perf: float,
    fps: float,
    debug_mode: bool,
    debug_info: dict[str, Any] | None,
) -> None:
    """ゲーム状態・指ホバー選択を更新し、現在フレームを描画して画面へ反映する。

    Args:
        screen: 描画先のウィンドウ Surface。
        renderer: 2.5D コース・UI・デバッグオーバーレイ描画を担うレンダラー。
        hover_ui: 1.0 秒指ホバー決定を管理するコントローラ。
        engine: 状態・判定・エフェクトを更新するゲームエンジン。
        stages: メニューカード生成に使用するステージメタデータ一覧。
        cached_cam_rgb: 背景表示用の RGB カメラ画像（未取得時は None）。
        fingers: 最新の左右 FingerState 辞書。
        now_perf: 単調増加の現在時刻（秒）。
        fps: 右下表示用の現在フレームレート。
        debug_mode: F3 MediaPipe デバッグ表示の有効フラグ。
        debug_info: HandTracker.get_debug_snapshot() が返した認識詳細辞書。
    """
    engine.update(fingers, now_perf)
    screen_state = get_screen_state(engine.state)
    buttons = screen_state.get_buttons(engine, stages)
    triggered = hover_ui.update_hover(buttons, fingers, now_perf)
    if triggered is not None:
        screen_state.handle_action(triggered, engine, hover_ui, now_perf)
        buttons = get_screen_state(engine.state).get_buttons(engine, stages)

    win_w, win_h = screen.get_size()
    mx, my = pygame.mouse.get_pos()
    mouse_norm = (mx / max(1, win_w), my / max(1, win_h)) if pygame.mouse.get_focused() else None
    renderer.render(
        screen, cached_cam_rgb, engine, fingers, now_perf, buttons, hover_ui.progress,
        mouse_norm, fps, debug_mode=debug_mode, debug_info=debug_info,
    )
    pygame.display.flip()


def _poll_camera_and_track(
    camera: FrameSource,
    tracker: HandTracker,
    screen: pygame.Surface,
    now_perf: float,
    start_wall: float,
    state: dict[str, Any],
) -> bool:
    """新規フレーム到着時またはアスペクト比変化時に推論と背景 RGB 更新を行う。

    Args:
        camera: 最新フレームを提供する物理またはネットワークカメラソース。
        tracker: MediaPipe で指先座標とデバッグ情報を推論するトラッカー。
        screen: 目標アスペクト比取得に使う現在のウィンドウ Surface。
        now_perf: 単調増加の現在時刻（秒）。
        start_wall: VIDEO モードのミリ秒タイムスタンプ起点時刻（秒）。
        state: last_seq / last_aspect / fingers / cached_cam_rgb を保持するループ状態辞書。
    """
    alive, raw_frame, seq = camera.get_latest()
    if not alive:
        print("[Error] Lost webcam feed.", file=sys.stderr)
        return False

    win_w, win_h = screen.get_size()
    target_aspect = win_w / max(1, win_h)
    if seq != state["last_seq"] or abs(target_aspect - state["last_aspect"]) > 1e-4:
        state["last_seq"] = seq
        state["last_aspect"] = target_aspect
        cropped_bgr = center_crop_cover(cv2.flip(raw_frame, 1), target_aspect)
        state["fingers"] = tracker.process(cropped_bgr, int((now_perf - start_wall) * 1000.0))
        state["cached_cam_rgb"] = _prepare_bg_rgb(cropped_bgr)
    return True


def _run_game_loop(
    screen: pygame.Surface,
    camera: FrameSource,
    tracker: HandTracker,
    engine: SlalomGameEngine,
    repository: StageRepository,
    stages: list[StageMetadata],
) -> int:
    """カメラ更新・ハンドトラッキング・ゲーム更新・60fps 描画のメインループを実行する。

    Args:
        screen: 表示先メインウィンドウ Surface。
        camera: 最新フレームを提供する物理またはネットワークカメラソース。
        tracker: MediaPipe で指先座標とデバッグ情報を推論するトラッカー。
        engine: ゲーム進行と判定を司る SlalomGameEngine。
        repository: メニュー復帰時にステージ一覧を再取得するリポジトリ。
        stages: 起動時に取得済みのステージ一覧。
    """
    renderer, hover_ui, clock = SlalomRenderer(), HoverUIController(), pygame.time.Clock()
    start_wall = time.perf_counter()
    debug_mode, last_state = False, engine.state
    cam_state: dict[str, Any] = {
        "last_seq": -1,
        "last_aspect": -1.0,
        "cached_cam_rgb": None,
        "fingers": {"left": FingerState(0.0, 0.0, False, False), "right": FingerState(0.0, 0.0, False, False)},
    }

    while True:
        now_perf = time.perf_counter()
        if engine.state == "menu" and last_state != "menu":
            stages = repository.list_stages()
        last_state = engine.state

        buttons = get_screen_state(engine.state).get_buttons(engine, stages)
        keep_running, screen, buttons, debug_mode = _process_pygame_events(
            screen, engine, hover_ui, stages, buttons, now_perf, debug_mode
        )
        if not keep_running:
            return 0
        if not _poll_camera_and_track(camera, tracker, screen, now_perf, start_wall, cam_state):
            return 1

        debug_info = tracker.get_debug_snapshot() if debug_mode else None
        _step_engine_and_render(
            screen, renderer, hover_ui, engine, stages, cam_state["cached_cam_rgb"],
            cam_state["fingers"], now_perf, clock.get_fps(), debug_mode, debug_info,
        )
        clock.tick(60)


def main() -> int:
    """依存コンポーネントを組み立て、Untitled26Dec を起動・終了クリーンアップする。"""
    args = parse_args()
    repository = StageRepository(STAGES_DIR)
    init_res = _init_engine_and_stages(args, repository)
    if init_res is None:
        return 1
    engine, stages = init_res

    camera = _open_camera_source(args)
    if camera is None:
        return 1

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


if __name__ == "__main__":
    raise SystemExit(main())
