"""F3 MediaPipe デバッグモード（ランドマーク収集・オーバーレイ描画・F3 トグル）の検証テスト。"""

from __future__ import annotations

import os
import unittest
from dataclasses import dataclass
from typing import Any
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

import main
from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.models import FingerState, HandDebugInfo
from untitled26dec.presentation.renderer import SlalomRenderer
from untitled26dec.presentation.widgets import HoverUIController


@dataclass
class _LM:
    x: float
    y: float
    z: float = 0.0


@dataclass
class _Cat:
    category_name: str


@dataclass
class _TasksRes:
    hand_landmarks: list[list[_LM]]
    handedness: list[list[_Cat]]


class _MockTasks:
    def __init__(self, result: _TasksRes) -> None:
        self.result = result

    def detect_for_video(self, mp_image: Any, timestamp_ms: int) -> _TasksRes:
        del mp_image, timestamp_ms
        return self.result


def _make_21_landmarks(tip_x: float, tip_y: float, index_up: bool) -> list[_LM]:
    lms = [_LM(tip_x, tip_y + 0.14) for _ in range(21)]
    lms[6] = _LM(tip_x, tip_y + 0.08 if index_up else tip_y - 0.08)
    lms[8] = _LM(tip_x, tip_y)
    return lms


class TestDebugMode(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pygame.init()
        pygame.font.init()

    @classmethod
    def tearDownClass(cls) -> None:
        pygame.quit()

    def test_hand_tracker_captures_21_landmarks_and_debug_snapshot(self) -> None:
        res = _TasksRes(
            [
                _make_21_landmarks(0.28, 0.45, index_up=True),
                _make_21_landmarks(0.72, 0.55, index_up=False),
            ],
            [[_Cat("Right")], [_Cat("Left")]],
        )
        tr = main.HandTracker.__new__(main.HandTracker)
        tr._smoothing = 0.5
        tr._prev = {}
        tr._backend = "tasks"
        tr._landmarker = _MockTasks(res)
        tr._hands = None
        tr._last_ts_ms = -1

        fingers = tr.process(np.zeros((360, 640, 3), dtype=np.uint8), 100)
        snap = tr.get_debug_snapshot()

        self.assertEqual(snap["backend"], "tasks")
        self.assertEqual(snap["infer_size"], (640, 360))
        self.assertGreaterEqual(snap["infer_ms"], 0.0)
        hands: list[HandDebugInfo] = snap["hands"]
        self.assertEqual(len(hands), 2)
        self.assertEqual(hands[0].side, "left")
        self.assertTrue(hands[0].active)
        self.assertEqual(len(hands[0].landmarks), 21)
        self.assertEqual(hands[1].side, "right")
        self.assertFalse(hands[1].active)
        self.assertEqual(len(hands[1].landmarks), 21)
        self.assertTrue(fingers["left"].active and not fingers["right"].active)

    def test_debug_overlay_renders_visibly_across_all_states(self) -> None:
        renderer = SlalomRenderer()
        surf_off = pygame.Surface((800, 450))
        surf_on = pygame.Surface((800, 450))
        engine = SlalomGameEngine("easy", initial_state="menu")
        fingers = {
            "left": FingerState(0.30, 0.50, True, True),
            "right": FingerState(0.70, 0.55, False, True),
        }
        debug_info = {
            "backend": "tasks",
            "infer_size": (640, 360),
            "infer_ms": 4.2,
            "hands": [
                HandDebugInfo(
                    side="left",
                    raw_label="Right",
                    landmarks=tuple((0.30, 0.50 + i * 0.005) for i in range(21)),
                    active=True,
                    raw_tip=(0.31, 0.49),
                    smoothed_tip=(0.30, 0.50),
                ),
                HandDebugInfo(
                    side="right",
                    raw_label="Left",
                    landmarks=tuple((0.70, 0.55 + i * 0.005) for i in range(21)),
                    active=False,
                    raw_tip=(0.70, 0.55),
                    smoothed_tip=(0.70, 0.55),
                ),
            ],
        }

        for state in ("menu", "playing", "result"):
            engine.state = state
            renderer.render(surf_off, None, engine, fingers, 1.0, debug_mode=False)
            renderer.render(surf_on, None, engine, fingers, 1.0, debug_mode=True, debug_info=debug_info)
            arr_off = pygame.surfarray.array3d(surf_off)
            arr_on = pygame.surfarray.array3d(surf_on)
            self.assertFalse(np.array_equal(arr_off, arr_on), f"Debug overlay had no visible effect in {state}")

    def test_f3_key_toggles_debug_mode_without_quitting(self) -> None:
        screen = pygame.Surface((800, 450))
        engine = SlalomGameEngine("easy", initial_state="playing")
        hover_ui = HoverUIController()
        stages = engine.list_available_stages()
        buttons = main.get_buttons_for_state(engine, stages)

        f3_event = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_F3})
        with mock.patch("pygame.event.get", return_value=[f3_event]):
            keep, _, _, dbg = main._process_pygame_events(screen, engine, hover_ui, stages, buttons, 1.0, False)
        self.assertTrue(keep)
        self.assertTrue(dbg)

        with mock.patch("pygame.event.get", return_value=[f3_event]):
            keep2, _, _, dbg2 = main._process_pygame_events(screen, engine, hover_ui, stages, buttons, 1.1, dbg)
        self.assertTrue(keep2)
        self.assertFalse(dbg2)


if __name__ == "__main__":
    unittest.main()
