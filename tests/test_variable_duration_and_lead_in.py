"""Tests for variable stage duration (short/long), lead_in_sec/offset_sec, and lead-in indicator."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.application.stage_repository import StageRepository
from untitled26dec.domain.models import FingerState
from untitled26dec.presentation.renderer import SlalomRenderer


def setUpModule() -> None:
    pygame.init()


def tearDownModule() -> None:
    pygame.quit()


class TestVariableDurationAndLeadIn(unittest.TestCase):
    def test_short_stage_auto_duration_12s_completes_without_30s_assumption(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "short_12s.json"
            # duration_sec omitted -> last gate at 10.0s + 2.0s outro = 12.0s
            path.write_text(
                json.dumps(
                    {
                        "stage_id": "short_12s",
                        "gates": [
                            {"time": 2.5, "left": {"x": 0.30, "y": 0.50, "width": 0.20}, "right": None},
                            {"time": 10.0, "left": None, "right": {"x": 0.70, "y": 0.50, "width": 0.20}},
                        ],
                        "tunnels": [],
                    }
                ),
                encoding="utf-8",
            )
            repo = StageRepository(Path(tmp))
            stage = repo.load("short_12s")
            self.assertAlmostEqual(stage.duration_sec, 12.0, places=3)

            engine = SlalomGameEngine("short_12s", initial_state="playing", repository=repo)
            base = engine.start_perf
            t = 0.0
            while t <= 12.1:
                engine.update(
                    {
                        "left": FingerState(0.30, 0.50, True, True),
                        "right": FingerState(0.70, 0.50, True, True),
                    },
                    base + t,
                )
                t += 1.0 / 30.0

            self.assertEqual(engine.state, "result")
            self.assertAlmostEqual(engine.elapsed, 12.0, places=3)
            assert engine.gates[0].left is not None and engine.gates[1].right is not None
            self.assertEqual(engine.gates[0].left.judge, "clean")
            self.assertEqual(engine.gates[1].right.judge, "clean")

    def test_long_stage_65s_runs_past_30s_and_completes_at_65s(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "long_65s.json"
            path.write_text(
                json.dumps(
                    {
                        "stage_id": "long_65s",
                        "duration_sec": 65.0,
                        "gates": [
                            {"time": 3.0, "left": {"x": 0.30, "y": 0.50, "width": 0.18}, "right": None},
                            {"time": 42.0, "left": None, "right": {"x": 0.70, "y": 0.50, "width": 0.18}},
                            {"time": 63.0, "left": {"x": 0.30, "y": 0.50, "width": 0.18}, "right": None},
                        ],
                        "tunnels": [],
                    }
                ),
                encoding="utf-8",
            )
            repo = StageRepository(Path(tmp))
            engine = SlalomGameEngine("long_65s", initial_state="playing", repository=repo)
            base = engine.start_perf
            fingers = {
                "left": FingerState(0.30, 0.50, True, True),
                "right": FingerState(0.70, 0.50, True, True),
            }

            # At 35s (well past old 30s limit) it must still be playing!
            t = 0.0
            while t <= 35.0:
                engine.update(fingers, base + t)
                t += 1.0 / 30.0
            self.assertEqual(engine.state, "playing")

            while t <= 65.2:
                engine.update(fingers, base + t)
                t += 1.0 / 30.0
            self.assertEqual(engine.state, "result")
            self.assertAlmostEqual(engine.elapsed, 65.0, places=3)
            assert engine.gates[2].left is not None
            self.assertEqual(engine.gates[2].left.judge, "clean")

    def test_explicit_lead_in_shifts_notes_and_displays_lead_in_indicator(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lead_in_test.json"
            # Note at song time 0.0s with lead_in_sec = 2.5 -> arrives at 2.5s
            path.write_text(
                json.dumps(
                    {
                        "stage_id": "lead_in_test",
                        "lead_in_sec": 2.5,
                        "gates": [
                            {"time": 0.0, "left": {"x": 0.30, "y": 0.52, "width": 0.20}, "right": None},
                        ],
                        "tunnels": [
                            {
                                "start_time": 1.5,
                                "end_time": 3.5,
                                "side": "right",
                                "width": 0.20,
                                "path": [{"t": 0.0, "x": 0.70, "y": 0.52}, {"t": 1.0, "x": 0.70, "y": 0.52}],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            repo = StageRepository(Path(tmp))
            stage = repo.load("lead_in_test")
            self.assertAlmostEqual(stage.lead_in_sec, 2.5, places=4)
            self.assertAlmostEqual(stage.gates[0].time_sec, 2.5, places=4)
            self.assertAlmostEqual(stage.tunnels[0].start_time, 4.0, places=4)
            self.assertAlmostEqual(stage.tunnels[0].end_time, 6.0, places=4)
            self.assertAlmostEqual(stage.duration_sec, 8.0, places=3)  # 6.0 + 2.0 outro

            engine = SlalomGameEngine("lead_in_test", initial_state="playing", repository=repo)
            renderer = SlalomRenderer()
            surf = pygame.Surface((1280, 720))
            cam = np.zeros((360, 640, 3), dtype=np.uint8)
            base = engine.start_perf

            # During lead-in (t=1.0s): is_in_lead_in is True, gate still pending, indicator renders cleanly
            idle = {"left": FingerState(0.0, 0.0, False, False), "right": FingerState(0.0, 0.0, False, False)}
            engine.update(idle, base + 1.0)
            self.assertTrue(engine.is_in_lead_in)
            self.assertAlmostEqual(engine.lead_in_remaining, 1.5, places=3)
            assert engine.gates[0].left is not None
            self.assertEqual(engine.gates[0].left.judge, "pending")
            renderer.render(surf, cam, engine, idle, base + 1.0, fps=60.0)

            # At t=2.5s: lead-in finished and first gate hits cleanly
            ready = {"left": FingerState(0.30, 0.52, True, True), "right": FingerState(0.70, 0.52, True, True)}
            engine.update(ready, base + 2.5)
            self.assertFalse(engine.is_in_lead_in)
            self.assertEqual(engine.gates[0].left.judge, "clean")

    def test_unspecified_lead_in_auto_guarantees_minimum_2s_buffer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "instant_start.json"
            # No lead_in_sec and first note at 0.2s -> must auto-shift by +1.8s so first note arrives at 2.0s
            path.write_text(
                json.dumps(
                    {
                        "stage_id": "instant_start",
                        "gates": [
                            {"time": 0.2, "left": {"x": 0.30, "y": 0.50, "width": 0.20}, "right": None},
                        ],
                        "tunnels": [],
                    }
                ),
                encoding="utf-8",
            )
            stage = StageRepository(Path(tmp)).load("instant_start")
            self.assertAlmostEqual(stage.lead_in_sec, 2.0, places=4)
            self.assertAlmostEqual(stage.gates[0].time_sec, 2.0, places=4)
            self.assertAlmostEqual(stage.duration_sec, 4.0, places=3)


if __name__ == "__main__":
    unittest.main()
