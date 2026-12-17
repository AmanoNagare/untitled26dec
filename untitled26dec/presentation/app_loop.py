"""Pygame イベント処理・カメラポーリング・60fps メインループ実行モジュール。"""

from __future__ import annotations

import sys
import time
from typing import Any

import cv2
import numpy as np
import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.application.stage_repository import StageRepository
from untitled26dec.domain.constants import HandSide
from untitled26dec.domain.models import FingerState, StageMetadata, UIButtonSpec
from untitled26dec.infrastructure.camera_sources import FrameSource, center_crop_cover
from untitled26dec.infrastructure.hand_tracker import HandTracker
from untitled26dec.presentation.renderer import SlalomRenderer
from untitled26dec.presentation.states import get_screen_state
from untitled26dec.presentation.widgets import HoverUIController


def process_pygame_events(screen: pygame.Surface, engine: SlalomGameEngine, hover_ui: HoverUIController, stages: list[StageMetadata], buttons: list[UIButtonSpec], now_perf: float, debug_mode: bool) -> tuple[bool, pygame.Surface, list[UIButtonSpec], bool]:
    """Pygame の終了・リサイズ・クリック・キー入力（F3 デバッグ切替含む）を処理する。"""
    win_w, win_h = screen.get_size()
    screen_state = get_screen_state(engine.state)

    for event in pygame.event.get():
        if event.type == pygame.QUIT: return False, screen, buttons, debug_mode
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
            if not screen_state.handle_keydown(event.key, engine, hover_ui, stages, now_perf): return False, screen, buttons, debug_mode
            screen_state = get_screen_state(engine.state)
            buttons = screen_state.get_buttons(engine, stages)
    return True, screen, buttons, debug_mode


def prepare_bg_rgb(cropped_bgr: np.ndarray) -> np.ndarray:
    """背景描画用に幅 960px 以下へ縮小した連続メモリの RGB 画像を返す。"""
    bg_h, bg_w = cropped_bgr.shape[:2]
    if bg_w > 960:
        new_h = max(1, int(round(bg_h * (960 / bg_w))))
        bg_bgr = cv2.resize(cropped_bgr, (960, new_h), interpolation=cv2.INTER_LINEAR)
    else: bg_bgr = cropped_bgr
    return np.ascontiguousarray(cv2.cvtColor(bg_bgr, cv2.COLOR_BGR2RGB))


def step_engine_and_render(screen: pygame.Surface, renderer: SlalomRenderer, hover_ui: HoverUIController, engine: SlalomGameEngine, stages: list[StageMetadata], cached_cam_rgb: np.ndarray | None, fingers: dict[HandSide, FingerState], now_perf: float, fps: float, debug_mode: bool, debug_info: dict[str, Any] | None) -> None:
    """ゲーム状態・指ホバー選択を更新し、現在フレームを描画して画面へ反映する。"""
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
    renderer.render(screen, cached_cam_rgb, engine, fingers, now_perf, buttons, hover_ui.progress, mouse_norm, fps, debug_mode, debug_info)
    pygame.display.flip()


def poll_camera_and_track(camera: FrameSource, tracker: HandTracker, screen: pygame.Surface, now_perf: float, start_wall: float, state: dict[str, Any]) -> bool:
    """新規フレーム到着時またはアスペクト比変化時に推論と背景 RGB 更新を行う。"""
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
        ts_ms = int((now_perf - start_wall) * 1000.0)
        state["fingers"] = tracker.process(cropped_bgr, ts_ms)
        state["cached_cam_rgb"] = prepare_bg_rgb(cropped_bgr)
    return True


def run_game_loop(screen: pygame.Surface, camera: FrameSource, tracker: HandTracker, engine: SlalomGameEngine, repository: StageRepository, stages: list[StageMetadata]) -> int:
    """カメラ更新・ハンドトラッキング・ゲーム更新・60fps 描画のメインループを実行する。"""
    renderer, hover_ui, clock = SlalomRenderer(), HoverUIController(), pygame.time.Clock()
    start_wall = time.perf_counter()
    debug_mode, last_state = False, engine.state
    empty_fingers = {"left": FingerState(0.0, 0.0, False, False), "right": FingerState(0.0, 0.0, False, False)}
    cam_state: dict[str, Any] = {"last_seq": -1, "last_aspect": -1.0, "cached_cam_rgb": None, "fingers": empty_fingers}

    while True:
        now_perf = time.perf_counter()
        if engine.state == "menu" and last_state != "menu": stages = repository.list_stages()
        last_state = engine.state

        buttons = get_screen_state(engine.state).get_buttons(engine, stages)
        keep_running, screen, buttons, debug_mode = process_pygame_events(screen, engine, hover_ui, stages, buttons, now_perf, debug_mode)
        if not keep_running: return 0
        if not poll_camera_and_track(camera, tracker, screen, now_perf, start_wall, cam_state): return 1

        debug_info = tracker.get_debug_snapshot() if debug_mode else None
        step_engine_and_render(screen, renderer, hover_ui, engine, stages, cam_state["cached_cam_rgb"], cam_state["fingers"], now_perf, clock.get_fps(), debug_mode, debug_info)
        clock.tick(60)
