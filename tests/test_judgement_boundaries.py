"""Gate judgement boundaries, resolution independence, duplicate guards, and FX caps."""

from __future__ import annotations

import math
import os
import unittest
from typing import Any

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main


def setUpModule() -> None: pygame.init()


def tearDownModule() -> None: pygame.quit()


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
    def _eval_gate_at_offset(self, ratio_x: float, ratio_y: float, active: bool = True, detected: bool = True, side: main.HandSide = "left") -> tuple[str, main.SlalomGameEngine]:
        gate = main.GateSpec(0, 2.0, main.GateSideSpec(0.30, 0.50, 0.18), main.GateSideSpec(0.70, 0.50, 0.18))
        stage = main.StageData("boundary", 10.0, 2.0, [gate], [])
        engine = _make_custom_engine(stage, 100.0)
        spec = gate.left if side == "left" else gate.right
        other = gate.right if side == "left" else gate.left
        assert spec is not None and other is not None
        rx, ry = main.SlalomGameEngine.get_gate_radii(spec)
        other_side: main.HandSide = "right" if side == "left" else "left"
        fingers: dict[main.HandSide, main.FingerState] = {
            side: main.FingerState(spec.x + rx * ratio_x, spec.y + ry * ratio_y, active, detected),
            other_side: main.FingerState(other.x, other.y, True, True),
        }
        t = 1.85
        while t <= 2.15:
            engine.update(fingers, 100.0 + t)
            t += 1.0 / 60.0
        side_rt = getattr(engine.gates[0], side)
        assert side_rt is not None
        return side_rt.judge, engine

    def test_horizontal_exact_thresholds(self) -> None:
        cases = ((0.0, "clean"), (0.59, "clean"), (-0.59, "clean"), (0.599, "clean"), (0.601, "near"), (0.61, "near"), (-0.61, "near"), (0.99, "near"), (0.999, "near"), (1.001, "miss"), (1.01, "miss"), (-1.01, "miss"))
        for r, expected in cases: self.assertEqual(self._eval_gate_at_offset(r, 0.0)[0], expected, f"ratio_x={r}")

    def test_vertical_exact_thresholds(self) -> None:
        cases = ((0.59, "clean"), (-0.59, "clean"), (0.599, "clean"), (0.601, "near"), (0.61, "near"), (-0.61, "near"), (0.999, "near"), (1.001, "miss"), (1.01, "miss"), (-1.01, "miss"))
        for r, expected in cases: self.assertEqual(self._eval_gate_at_offset(0.0, r)[0], expected, f"ratio_y={r}")

    def test_diagonal_four_quadrants_thresholds(self) -> None:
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
            hw, hh = max(8, int(rx * scale * width)), max(10, int(ry * scale * height))
            self.assertAlmostEqual(hw / width, rx, delta=2.0 / width)
            self.assertAlmostEqual(hh / height, ry, delta=2.0 / height)
            for frac in (0.59, 0.61, 1.01):
                px, py = (spec.x + rx * frac) * width, spec.y * height
                self.assertAlmostEqual(math.hypot(((px / width) - spec.x) / rx, ((py / height) - spec.y) / ry), frac, places=6)

    def test_judge_window_captures_best_distance_within_window(self) -> None:
        stage = main.StageData("window", 10.0, 2.0, [main.GateSpec(0, 2.0, main.GateSideSpec(0.30, 0.50, 0.18), None)], [])
        engine = _make_custom_engine(stage, 100.0)
        off = main.FingerState(0, 0, False, False)
        engine.update({"left": main.FingerState(0.80, 0.50, True, True), "right": off}, 101.92)
        engine.update({"left": main.FingerState(0.30, 0.50, True, True), "right": off}, 101.97)
        engine.update({"left": main.FingerState(0.80, 0.50, True, True), "right": off}, 102.04)
        assert engine.gates[0].left is not None
        self.assertEqual(engine.gates[0].left.judge, "clean")

    def test_no_duplicate_judgement_under_high_fps(self) -> None:
        gate = main.GateSpec(0, 2.0, main.GateSideSpec(0.30, 0.50, 0.18), main.GateSideSpec(0.70, 0.50, 0.18))
        engine = _make_custom_engine(main.StageData("nodup", 10.0, 2.0, [gate], []), 100.0)
        calls: list[tuple[int, str]] = []
        orig = engine._finalize_side

        def spy(side_rt: Any, spec: Any, judge: Any, now_perf: float) -> None:
            calls.append((id(side_rt), judge))
            orig(side_rt, spec, judge, now_perf)

        engine._finalize_side = spy  # type: ignore[method-assign]
        fingers = {"left": main.FingerState(0.30, 0.50, True, True), "right": main.FingerState(0.70 + 0.09 * 0.80, 0.50, True, True)}
        for i in range(60): engine.update(fingers, 100.0 + 1.80 + i * 0.008)
        self.assertEqual(len([c for c in calls if c[0] == id(engine.gates[0].left)]), 1)
        self.assertEqual(len([c for c in calls if c[0] == id(engine.gates[0].right)]), 1)

    def test_single_sided_null_gate_emits_no_phantom_miss_or_fx(self) -> None:
        gates = [main.GateSpec(0, 2.0, main.GateSideSpec(0.30, 0.50, 0.18), None), main.GateSpec(1, 3.5, None, main.GateSideSpec(0.70, 0.50, 0.18))]
        engine = _make_custom_engine(main.StageData("single", 10.0, 2.0, gates, []), 100.0)
        self.assertIsNone(engine.gates[0].right)
        self.assertIsNone(engine.gates[1].left)
        off = main.FingerState(0, 0, False, False)
        for i in range(30): engine.update({"left": main.FingerState(0.30, 0.50, True, True), "right": off}, 100.0 + 1.85 + i * 0.01)
        self.assertEqual(engine.miss_flash_until, 0.0)
        for i in range(30): engine.update({"left": off, "right": main.FingerState(0.70, 0.50, True, True)}, 100.0 + 3.35 + i * 0.01)
        self.assertEqual(engine.miss_flash_until, 0.0)
        assert engine.gates[0].left is not None and engine.gates[1].right is not None
        self.assertEqual((engine.gates[0].left.judge, engine.gates[1].right.judge), ("clean", "clean"))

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
        for i in range(50): engine._emit_judge_fx(0.5, 0.5, 0.18, "clean", 200.0 + i * 0.001)
        self.assertLessEqual(len(engine.particles), main.SlalomGameEngine.MAX_PARTICLES)
        self.assertLessEqual(len(engine.ripples), main.SlalomGameEngine.MAX_RIPPLES)


if __name__ == "__main__": unittest.main()
