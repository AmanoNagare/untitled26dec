"""Comprehensive domain-layer baseline tests (math, models, events, judge strategies)."""

from __future__ import annotations

import unittest

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.events import JudgeEvent, StateChangedEvent
from untitled26dec.domain.models import (
    FingerState, GateRuntime, GateSideRuntime, GateSideSpec, GateSpec,
    StageData, TunnelRuntime, TunnelSpec, TunnelWaypoint, blend_rgb, catmull_rom, clamp,
)
from untitled26dec.domain.notes import (
    GateJudgeStrategy, TunnelJudgeStrategy, compute_radii_for_width, compute_rect_norm_dist,
)


class TestDomainModelsAndJudges(unittest.TestCase):
    def test_clamp_catmull_rom_and_blend_rgb(self) -> None:
        self.assertEqual(clamp(-5.0, 0.0, 1.0), 0.0)
        self.assertEqual(clamp(5.0, 0.0, 1.0), 1.0)
        self.assertEqual(clamp(0.4, 0.0, 1.0), 0.4)
        self.assertAlmostEqual(catmull_rom(0.0, 1.0, 2.0, 3.0, 0.0), 1.0, places=6)
        self.assertAlmostEqual(catmull_rom(0.0, 1.0, 2.0, 3.0, 1.0), 2.0, places=6)
        self.assertAlmostEqual(catmull_rom(0.0, 1.0, 2.0, 3.0, 0.5), 1.5, places=6)
        self.assertEqual(blend_rgb((0, 100, 200), (100, 200, 100), 0.0), (0, 100, 200))
        self.assertEqual(blend_rgb((0, 100, 200), (100, 200, 100), 1.0), (100, 200, 100))
        self.assertEqual(blend_rgb((0, 100, 200), (100, 200, 100), 0.5), (50, 150, 150))
        self.assertEqual(blend_rgb((10, 20, 30), (200, 210, 220), -1.0), (10, 20, 30))
        self.assertEqual(blend_rgb((10, 20, 30), (200, 210, 220), 2.5), (200, 210, 220))

    def test_tunnel_spec_sampling_variants(self) -> None:
        single = TunnelSpec(0, 1.0, 3.0, "left", 0.2, [TunnelWaypoint(0.0, 0.3, 0.5)])
        self.assertEqual(single.sample(0.5), (0.3, 0.5))
        linear = TunnelSpec(0, 1.0, 3.0, "left", 0.2, [TunnelWaypoint(0.0, 0.2, 0.4), TunnelWaypoint(1.0, 0.6, 0.8)])
        self.assertEqual(linear.sample(-0.5), (0.2, 0.4))
        self.assertEqual(linear.sample(1.5), (0.6, 0.8))
        mx, my = linear.sample_at_time(2.0)
        self.assertAlmostEqual(mx, 0.4, places=5)
        self.assertAlmostEqual(my, 0.6, places=5)
        curved_pts = [TunnelWaypoint(0.0, 0.2, 0.5), TunnelWaypoint(0.5, 0.4, 0.3), TunnelWaypoint(1.0, 0.2, 0.6)]
        curved = TunnelSpec(0, 2.0, 2.0, "right", 0.2, curved_pts)
        cx, cy = curved.sample(0.5)
        self.assertAlmostEqual(cx, 0.4, places=5)
        self.assertAlmostEqual(cy, 0.3, places=5)
        zx, zy = curved.sample_at_time(2.0)
        self.assertTrue(0.0 <= zx <= 1.0 and 0.0 <= zy <= 1.0)

    def test_stage_data_title_and_gate_runtime_init(self) -> None:
        st_auto = StageData("my_custom-stage", 10.0, 2.0, [], [])
        self.assertEqual(st_auto.title, "MY CUSTOM STAGE")
        st_named = StageData("my_custom", 10.0, 2.0, [], [], title="Custom Title")
        self.assertEqual(st_named.title, "Custom Title")
        spec_l = GateSpec(0, 2.0, GateSideSpec(0.3, 0.5, 0.2), None)
        rt_l = GateRuntime(spec=spec_l)
        self.assertIsNotNone(rt_l.left)
        self.assertIsNone(rt_l.right)
        pre = GateSideRuntime(judge="clean", best_norm_dist=0.1, judged_at=5.0)
        rt_pre = GateRuntime(spec=spec_l, left=pre)
        self.assertIs(rt_pre.left, pre)

    def test_radii_and_rect_norm_dist(self) -> None:
        rx, ry = compute_radii_for_width(0.20, 1.25)
        self.assertAlmostEqual(rx, 0.10, places=6)
        self.assertAlmostEqual(ry, 0.125, places=6)
        tiny_rx, tiny_ry = compute_radii_for_width(0.0, 1.25)
        self.assertEqual((tiny_rx, tiny_ry), (1e-4, 1e-4))
        self.assertAlmostEqual(compute_rect_norm_dist(0.35, 0.50, 0.30, 0.50, 0.10, 0.125), 0.5, places=6)
        self.assertAlmostEqual(compute_rect_norm_dist(0.32, 0.625, 0.30, 0.50, 0.10, 0.125), 1.0, places=6)

    def test_gate_strategy_unsorted_and_finalize_remaining(self) -> None:
        g_late = GateRuntime(spec=GateSpec(0, 5.0, GateSideSpec(0.3, 0.5, 0.2), None))
        g_early = GateRuntime(spec=GateSpec(1, 2.0, GateSideSpec(0.3, 0.5, 0.2), None))
        results: list[tuple[int, str]] = []

        def on_fin(side_rt: GateSideRuntime, spec: GateSideSpec, judge: str, now: float) -> None:
            del spec
            side_rt.judge = judge  # type: ignore[assignment]
            side_rt.judged_at = now
            results.append((id(side_rt), judge))

        strat = GateJudgeStrategy([g_late, g_early], on_fin)
        fingers = {"left": FingerState(0.3, 0.5, True, True), "right": FingerState(0.0, 0.0, False, False)}
        strat.update(2.0, fingers, 102.0)
        assert g_early.left is not None and g_late.left is not None
        self.assertEqual(g_early.left.judge, "clean")
        self.assertEqual(g_late.left.judge, "pending")
        strat.finalize_remaining(105.0)
        self.assertEqual(g_late.left.judge, "miss")
        self.assertEqual(len(results), 2)

    def test_tunnel_strategy_unsorted_grace_total_outside_and_finalize(self) -> None:
        pts = [TunnelWaypoint(0.0, 0.3, 0.5), TunnelWaypoint(1.0, 0.3, 0.5)]
        t_late = TunnelRuntime(spec=TunnelSpec(0, 6.0, 8.0, "left", 0.2, pts))
        t_early = TunnelRuntime(spec=TunnelSpec(1, 2.0, 5.0, "left", 0.2, pts))
        finalized: list[tuple[int, str]] = []

        def on_fin(rt: TunnelRuntime, judge: str, x: float, y: float, now: float) -> None:
            del x, y
            rt.judge = judge  # type: ignore[assignment]
            rt.judged_at = now
            finalized.append((rt.spec.index, judge))

        strat = TunnelJudgeStrategy([t_late, t_early], on_fin)
        # During entry grace (<0.14s) outside does not accumulate outside_streak/total_outside
        far = {"left": FingerState(0.9, 0.9, True, True), "right": FingerState(0.0, 0.0, False, False)}
        strat.update(2.05, far, 102.05)
        self.assertEqual(t_early.outside_streak, 0.0)
        self.assertEqual(t_early.total_outside, 0.0)
        # Enter cleanly, then accumulate total_outside via multiple short exits (<streak cap each)
        center = {"left": FingerState(0.3, 0.5, True, True), "right": FingerState(0.0, 0.0, False, False)}
        mild_out = {"left": FingerState(0.415, 0.5, True, True), "right": FingerState(0.0, 0.0, False, False)}
        t = 2.15
        strat.update(t, center, 100.0 + t)
        for _ in range(4):
            for _ in range(8):
                t += 0.015
                strat.update(t, mild_out, 100.0 + t)
            t += 0.02
            strat.update(t, center, 100.0 + t)
        self.assertEqual(t_early.judge, "miss")
        # Finalize remaining unentered late tunnel -> miss
        strat.finalize_remaining(110.0)
        self.assertEqual(t_late.judge, "miss")
        self.assertEqual(len(finalized), 2)

    def test_state_changed_and_judge_events_recorded(self) -> None:
        engine = SlalomGameEngine("easy", initial_state="menu")
        initial_count = len(engine.state_events)
        engine.return_to_menu()
        self.assertEqual(len(engine.state_events), initial_count)
        engine.start_game(now_perf=10.0)
        self.assertIsInstance(engine.state_events[-1], StateChangedEvent)
        self.assertEqual(engine.state_events[-1].previous_state, "menu")
        self.assertEqual(engine.state_events[-1].new_state, "playing")
        idle = {"left": FingerState(0.0, 0.0, False, False), "right": FingerState(0.0, 0.0, False, False)}
        engine.update(idle, 10.0 + engine.stage.duration_sec + 0.5)
        self.assertEqual(engine.state_events[-1].new_state, "result")
        self.assertTrue(len(engine.events) > 0 and all(isinstance(e, JudgeEvent) for e in engine.events))


if __name__ == "__main__":
    unittest.main()
