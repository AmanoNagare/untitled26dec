"""Comprehensive baseline tests for main.py CLI parsing, init helpers, and loop functions."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

import main
from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.application.stage_repository import StageRepository
from untitled26dec.domain.models import FingerState
from untitled26dec.presentation.renderer import SlalomRenderer
from untitled26dec.presentation.widgets import HoverUIController


def setUpModule() -> None:
    pygame.init()
    pygame.font.init()


def tearDownModule() -> None:
    pygame.quit()


class _DummyCamera:
    def __init__(self, alive: bool = True, seq: int = 1) -> None:
        self.alive = alive
        self.seq = seq
        self.frame = np.full((360, 640, 3), (10, 20, 30), dtype=np.uint8)

    def get_latest(self) -> tuple[bool, np.ndarray, int]:
        return self.alive, self.frame, self.seq


class _DummyTracker:
    def __init__(self) -> None:
        self.calls: int = 0

    def process(self, bgr: np.ndarray, ts_ms: int) -> dict[str, FingerState]:
        del bgr, ts_ms
        self.calls += 1
        return {"left": FingerState(0.3, 0.5, True, True), "right": FingerState(0.7, 0.5, True, True)}


class TestMainLoopAndCli(unittest.TestCase):
    def test_parse_args_defaults_and_custom_flags(self) -> None:
        with mock.patch.object(sys, "argv", ["main.py"]):
            args = main.parse_args()
            self.assertIsNone(args.stage)
            self.assertEqual((args.camera, args.width, args.height), ("0", 1280, 720))
            self.assertFalse(args.network_cam)
        argv = ["main.py", "--stage", "hard", "--camera", "1", "--network-cam", "--network-url", "http://10.0.0.2:9000", "--width", "800", "--height", "600"]
        with mock.patch.object(sys, "argv", argv):
            args = main.parse_args()
            self.assertEqual((args.stage, args.camera, args.network_cam), ("hard", "1", True))
            self.assertEqual((args.network_url, args.width, args.height), ("http://10.0.0.2:9000", 800, 600))

    def test_init_engine_and_stages_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty_repo = StageRepository(Path(tmp))
            args = argparse.Namespace(stage=None)
            self.assertIsNone(main._init_engine_and_stages(args, empty_repo))

        res = main._init_engine_and_stages(argparse.Namespace(stage="easy"), StageRepository())
        self.assertIsNotNone(res)
        assert res is not None
        self.assertEqual(res[0].stage.stage_id, "easy")
        self.assertEqual(res[0].state, "menu")

    def test_open_camera_source_routing(self) -> None:
        args_net = argparse.Namespace(camera="0", network_cam=True, network_url="http://127.0.0.1:8765", width=640, height=360)
        with mock.patch.object(main, "open_camera", return_value="CAM") as m_open:
            self.assertEqual(main._open_camera_source(args_net), "CAM")
            m_open.assert_called_once_with("http://127.0.0.1:8765", 640, 360)

        args_http = argparse.Namespace(camera="http://10.0.0.5:8765", network_cam=True, network_url="http://localhost:8765", width=640, height=360)
        with mock.patch.object(main, "open_camera", return_value=None) as m_open:
            self.assertIsNone(main._open_camera_source(args_http))
            m_open.assert_called_once_with("http://10.0.0.5:8765", 640, 360)

    def test_prepare_bg_rgb_downscale_and_bgr_to_rgb(self) -> None:
        big = np.full((1080, 1920, 3), (10, 20, 200), dtype=np.uint8)
        rgb_big = main._prepare_bg_rgb(big)
        self.assertEqual(rgb_big.shape, (540, 960, 3))
        self.assertEqual(tuple(int(v) for v in rgb_big[0, 0]), (200, 20, 10))
        small = np.full((360, 640, 3), (5, 15, 25), dtype=np.uint8)
        rgb_small = main._prepare_bg_rgb(small)
        self.assertEqual(rgb_small.shape, (360, 640, 3))

    def test_process_pygame_events_quit_resize_click_and_keys(self) -> None:
        screen = pygame.display.set_mode((800, 450), pygame.RESIZABLE)
        engine = SlalomGameEngine("normal", initial_state="menu")
        hover = HoverUIController()
        stages = engine.list_available_stages()
        buttons = main.get_buttons_for_state(engine, stages)

        # QUIT event stops loop
        with mock.patch("pygame.event.get", return_value=[pygame.event.Event(pygame.QUIT)]):
            keep, _, _, _ = main._process_pygame_events(screen, engine, hover, stages, buttons, 1.0, False)
            self.assertFalse(keep)

        # VIDEORESIZE clamps below 640x360
        with mock.patch("pygame.event.get", return_value=[pygame.event.Event(pygame.VIDEORESIZE, {"w": 300, "h": 200})]):
            keep, screen, _, _ = main._process_pygame_events(screen, engine, hover, stages, buttons, 1.1, False)
            self.assertTrue(keep)
            self.assertEqual(screen.get_size(), (640, 360))

        # Left click on START transitions menu -> playing
        start_btn = next(b for b in buttons if b.button_id == "action:start")
        cx = int((start_btn.rect[0] + start_btn.rect[2] * 0.5) * 640)
        cy = int((start_btn.rect[1] + start_btn.rect[3] * 0.5) * 360)
        click_ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": (cx, cy)})
        with mock.patch("pygame.event.get", return_value=[click_ev]):
            keep, screen, buttons, _ = main._process_pygame_events(screen, engine, hover, stages, buttons, 2.0, False)
            self.assertTrue(keep)
            self.assertEqual(engine.state, "playing")

        # Key Q exits
        with mock.patch("pygame.event.get", return_value=[pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_q})]):
            keep, _, _, _ = main._process_pygame_events(screen, engine, hover, stages, buttons, 2.5, False)
            self.assertFalse(keep)

    def test_poll_camera_and_track_and_step_render(self) -> None:
        screen = pygame.Surface((800, 450))
        cam = _DummyCamera(alive=True, seq=1)
        tracker = _DummyTracker()
        state: dict[str, Any] = {"last_seq": -1, "last_aspect": -1.0, "cached_cam_rgb": None, "fingers": {}}

        self.assertTrue(main._poll_camera_and_track(cam, tracker, screen, 10.0, 9.0, state))  # type: ignore[arg-type]
        self.assertEqual(tracker.calls, 1)
        self.assertIsNotNone(state["cached_cam_rgb"])
        # Same seq & aspect -> skip re-tracking
        self.assertTrue(main._poll_camera_and_track(cam, tracker, screen, 10.1, 9.0, state))  # type: ignore[arg-type]
        self.assertEqual(tracker.calls, 1)
        # Dead camera -> False
        cam.alive = False
        self.assertFalse(main._poll_camera_and_track(cam, tracker, screen, 10.2, 9.0, state))  # type: ignore[arg-type]

        # _step_engine_and_render runs cleanly
        disp = pygame.display.set_mode((800, 450))
        engine = SlalomGameEngine("easy", initial_state="menu")
        renderer = SlalomRenderer()
        hover = HoverUIController()
        stages = engine.list_available_stages()
        fingers = {"left": FingerState(0.3, 0.5, True, True), "right": FingerState(0.7, 0.5, True, True)}
        main._step_engine_and_render(disp, renderer, hover, engine, stages, state["cached_cam_rgb"], fingers, 10.0, 60.0, False, None)


if __name__ == "__main__":
    unittest.main()
