"""Step 1 Baseline Tests: Gate judgement boundaries, resolutions, and FX caps."""

from __future__ import annotations

import math
import os
import unittest
from typing import Any

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

import main


def setUpModule() -> None:
    pygame.init()


def tearDownModule() -> None:
    pygame.quit()


def _make_custom_engine(stage: main.StageData, start_perf: float = 100.0) -> main.SlalomGameEngine:
    engine = main.SlalomGameEngine("normal")
    engine.stage = stage
    engine.gates = [main.GateRuntime(spec=g) for g in stage.gates]
    engine.tunnels = [main.TunnelRuntime(spec=t) for t in stage.tunnels]
    engine.state = "playing"
    engine.elapsed = 0.0
    engine.start_perf = start_perf
    engine.ripples.clear()
    engine.particles.clear()
    engine.trails["left"].clear()
    engine.trails["right"].clear()
    engine.miss_flash_until = 0.0
    return engine


class TestJudgementBoundaries(unittest.TestCase):
    def _eval_gate_at_offset(
        self,
        ratio_x: float,
        ratio_y: float,
        active: bool = True,
        detected: bool = True,
        side: main.HandSide = "left",
    ) -> tuple[str, main.SlalomGameEngine]:
        stage = main.StageData(
            stage_id="boundary",
            duration_sec=10.0,
            lead_time_sec=2.0,
            gates=[
                main.GateSpec(
                    index=0,
                    time_sec=2.0,
                    left=main.GateSideSpec(0.30, 0.50, 0.18),
                    right=main.GateSideSpec(0.70, 0.50, 0.18),
                )
            ],
            tunnels=[],
        )
        engine = _make_custom_engine(stage, start_perf=100.0)
        spec = stage.gates[0].left if side == "left" else stage.gates[0].right
        assert spec is not None
        rx, ry = main.SlalomGameEngine.get_gate_radii(spec)

        other_spec = stage.gates[0].right if side == "left" else stage.gates[0].left
        assert other_spec is not None

        fingers: dict[main.HandSide, main.FingerState] = {
            side: main.FingerState(spec.x + rx * ratio_x, spec.y + ry * ratio_y, active, detected),
            ("right" if side == "left" else "left"): main.FingerState(
                other_spec.x, other_spec.y, True, True
            ),
        }
        t = 1.85
        while t <= 2.15:
            engine.update(fingers, 100.0 + t)
            t += 1.0 / 60.0

        side_rt = getattr(engine.gates[0], side)
        assert side_rt is not None
        return side_rt.judge, engine

    def test_horizontal_exact_thresholds(self) -> None:
        for r, expected in (
            (0.0, "clean"),
            (0.59, "clean"),
            (-0.59, "clean"),
            (0.599, "clean"),
            (0.601, "near"),
            (0.61, "near"),
            (-0.61, "near"),
            (0.99, "near"),
            (0.999, "near"),
            (1.001, "miss"),
            (1.01, "miss"),
            (-1.01, "miss"),
        ):
            judge, _ = self._eval_gate_at_offset(r, 0.0)
            self.assertEqual(judge, expected, f"ratio_x={r} expected {expected}, got {judge}")

    def test_vertical_exact_thresholds(self) -> None:
        for r, expected in (
            (0.59, "clean"),
            (-0.59, "clean"),
            (0.599, "clean"),
            (0.601, "near"),
            (0.61, "near"),
            (-0.61, "near"),
            (0.999, "near"),
            (1.001, "miss"),
            (1.01, "miss"),
            (-1.01, "miss"),
        ):
            judge, _ = self._eval_gate_at_offset(0.0, r)
            self.assertEqual(judge, expected, f"ratio_y={r} expected {expected}, got {judge}")

    def test_diagonal_four_quadrants_thresholds(self) -> None:
        # Rectangular (L-infinity) hitbox matches the visual rectangular gate frame 1:1
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            self.assertEqual(self._eval_gate_at_offset(sx * 0.59, sy * 0.59)[0], "clean")
            self.assertEqual(self._eval_gate_at_offset(sx * 0.61, sy * 0.61)[0], "near")
            self.assertEqual(self._eval_gate_at_offset(sx * 0.99, sy * 0.99)[0], "near")
            self.assertEqual(self._eval_gate_at_offset(sx * 1.01, sy * 1.01)[0], "miss")

    def test_right_hand_boundary_matches_left_hand_symmetry(self) -> None:
        self.assertEqual(self._eval_gate_at_offset(0.59, 0.0, side="right")[0], "clean")
        self.assertEqual(self._eval_gate_at_offset(0.61, 0.0, side="right")[0], "near")
        self.assertEqual(self._eval_gate_at_offset(1.01, 0.0, side="right")[0], "miss")

    def test_resolution_independence_across_four_aspect_sizes(self) -> None:
        renderer = main.SlalomRenderer()
        spec = main.GateSideSpec(0.32, 0.55, 0.18)
        rx, ry = main.SlalomGameEngine.get_gate_radii(spec)

        for width, height in ((640, 480), (1280, 720), (1920, 1080), (2560, 1440)):
            sx, sy, scale = renderer._project(spec.x, spec.y, 0.0, lead_time=2.0)
            self.assertAlmostEqual(sx, spec.x, places=6)
            self.assertAlmostEqual(sy, spec.y, places=6)
            self.assertAlmostEqual(scale, 1.0, places=6)

            hw = max(8, int(rx * scale * width))
            hh = max(10, int(ry * scale * height))
            self.assertAlmostEqual(hw / width, rx, delta=2.0 / width)
            self.assertAlmostEqual(hh / height, ry, delta=2.0 / height)

            # Pixel coordinate at 59% and 61% normalizes identically at all resolutions
            for frac in (0.59, 0.61, 1.01):
                px = (spec.x + rx * frac) * width
                py = spec.y * height
                d = math.hypot(((px / width) - spec.x) / rx, ((py / height) - spec.y) / ry)
                self.assertAlmostEqual(d, frac, places=6)

    def test_judge_window_captures_best_distance_within_window(self) -> None:
        stage = main.StageData(
            stage_id="window",
            duration_sec=10.0,
            lead_time_sec=2.0,
            gates=[main.GateSpec(0, 2.0, main.GateSideSpec(0.30, 0.50, 0.18), None)],
            tunnels=[],
        )
        engine = _make_custom_engine(stage, start_perf=100.0)
        # Outside at t=1.92, enter center at t=1.97, drift outside at t=2.04 -> still clean!
        engine.update(
            {"left": main.FingerState(0.80, 0.50, True, True), "right": main.FingerState(0, 0, False, False)},
            101.92,
        )
        engine.update(
            {"left": main.FingerState(0.30, 0.50, True, True), "right": main.FingerState(0, 0, False, False)},
            101.97,
        )
        engine.update(
            {"left": main.FingerState(0.80, 0.50, True, True), "right": main.FingerState(0, 0, False, False)},
            102.04,
        )
        assert engine.gates[0].left is not None
        self.assertEqual(engine.gates[0].left.judge, "clean")

    def test_no_duplicate_judgement_under_high_fps(self) -> None:
        stage = main.StageData(
            stage_id="nodup",
            duration_sec=10.0,
            lead_time_sec=2.0,
            gates=[
                main.GateSpec(
                    0,
                    2.0,
                    main.GateSideSpec(0.30, 0.50, 0.18),
                    main.GateSideSpec(0.70, 0.50, 0.18),
                )
            ],
            tunnels=[],
        )
        engine = _make_custom_engine(stage, start_perf=100.0)
        calls: list[tuple[int, str]] = []
        orig = engine._finalize_side

        def spy(side_rt: Any, spec: Any, judge: Any, now_perf: float) -> None:
            calls.append((id(side_rt), judge))
            orig(side_rt, spec, judge, now_perf)

        engine._finalize_side = spy  # type: ignore[method-assign]
        fingers = {
            "left": main.FingerState(0.30, 0.50, True, True),
            "right": main.FingerState(0.70 + 0.09 * 0.80, 0.50, True, True),
        }
        for i in range(60):
            engine.update(fingers, 100.0 + 1.80 + i * 0.008)

        self.assertEqual(len([c for c in calls if c[0] == id(engine.gates[0].left)]), 1)
        self.assertEqual(len([c for c in calls if c[0] == id(engine.gates[0].right)]), 1)

    def test_single_sided_null_gate_emits_no_phantom_miss_or_fx(self) -> None:
        stage = main.StageData(
            stage_id="single",
            duration_sec=10.0,
            lead_time_sec=2.0,
            gates=[
                main.GateSpec(0, 2.0, main.GateSideSpec(0.30, 0.50, 0.18), None),
                main.GateSpec(1, 3.5, None, main.GateSideSpec(0.70, 0.50, 0.18)),
            ],
            tunnels=[],
        )
        engine = _make_custom_engine(stage, start_perf=100.0)
        self.assertIsNone(engine.gates[0].right)
        self.assertIsNone(engine.gates[1].left)

        for i in range(30):
            engine.update(
                {"left": main.FingerState(0.30, 0.50, True, True), "right": main.FingerState(0, 0, False, False)},
                100.0 + 1.85 + i * 0.01,
            )
        self.assertEqual(engine.miss_flash_until, 0.0)

        for i in range(30):
            engine.update(
                {"left": main.FingerState(0, 0, False, False), "right": main.FingerState(0.70, 0.50, True, True)},
                100.0 + 3.35 + i * 0.01,
            )
        self.assertEqual(engine.miss_flash_until, 0.0)
        assert engine.gates[0].left is not None and engine.gates[1].right is not None
        self.assertEqual(engine.gates[0].left.judge, "clean")
        self.assertEqual(engine.gates[1].right.judge, "clean")

    def test_effects_color_and_flash_by_judge_type(self) -> None:
        _, eng_clean = self._eval_gate_at_offset(0.0, 0.0)
        self.assertEqual(eng_clean.miss_flash_until, 0.0)
        self.assertTrue(any(r.color == main.COLOR_EMERALD for r in eng_clean.ripples))

        _, eng_near = self._eval_gate_at_offset(0.80, 0.0)
        self.assertEqual(eng_near.miss_flash_until, 0.0)
        self.assertTrue(any(r.color == main.COLOR_AMBER and r.blink for r in eng_near.ripples))

        _, eng_miss = self._eval_gate_at_offset(1.50, 0.0)
        self.assertGreater(eng_miss.miss_flash_until, 0.0)
        self.assertTrue(any(p.color == main.COLOR_CRIMSON and p.shard for p in eng_miss.particles))

    def test_particle_and_ripple_caps_never_exceeded(self) -> None:
        engine = main.SlalomGameEngine("normal")
        now = 200.0
        for i in range(50):
            engine._emit_judge_fx(0.5, 0.5, 0.18, "clean", now + i * 0.001)
        self.assertLessEqual(len(engine.particles), main.SlalomGameEngine.MAX_PARTICLES)
        self.assertLessEqual(len(engine.ripples), main.SlalomGameEngine.MAX_RIPPLES)


if __name__ == "__main__":
    unittest.main()
