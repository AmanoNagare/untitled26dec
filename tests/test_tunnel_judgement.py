"""Step 1 Baseline Tests: Continuous tunnel tracking and edge cases."""

from __future__ import annotations

import unittest
from typing import Any

import main


def _make_tunnel_engine(
    side: main.HandSide = "left",
    waypoints: list[main.TunnelWaypoint] | None = None,
    width: float = 0.16,
    start_time: float = 2.0,
    end_time: float = 5.0,
) -> main.SlalomGameEngine:
    pts = waypoints or [
        main.TunnelWaypoint(0.0, 0.28, 0.55),
        main.TunnelWaypoint(0.5, 0.36, 0.45),
        main.TunnelWaypoint(1.0, 0.28, 0.55),
    ]
    stage = main.StageData(
        stage_id="tun_unit",
        duration_sec=10.0,
        lead_time_sec=1.8,
        gates=[],
        tunnels=[main.TunnelSpec(0, start_time, end_time, side, width, pts)],
    )
    engine = main.SlalomGameEngine("normal")
    engine.stage = stage
    engine.gates = []
    engine.tunnels = [main.TunnelRuntime(spec=stage.tunnels[0])]
    engine.state = "playing"
    engine.elapsed = 0.0
    engine.start_perf = 100.0
    engine.ripples.clear()
    engine.particles.clear()
    engine.miss_flash_until = 0.0
    return engine


class TestTunnelJudgement(unittest.TestCase):
    def test_straight_tunnel_clean_completion(self) -> None:
        engine = _make_tunnel_engine(
            side="right",
            waypoints=[main.TunnelWaypoint(0.0, 0.68, 0.52), main.TunnelWaypoint(1.0, 0.68, 0.52)],
            width=0.22,
        )
        t = 1.8
        while t <= 5.2:
            fingers = {
                "left": main.FingerState(0.25, 0.50, True, True),
                "right": main.FingerState(0.68, 0.52, True, True),
            }
            engine.update(fingers, 100.0 + t)
            t += 1.0 / 60.0
        self.assertEqual(engine.tunnels[0].judge, "clean")
        self.assertEqual(engine.miss_flash_until, 0.0)

    def test_curved_tunnel_clean_completion(self) -> None:
        engine = _make_tunnel_engine(side="left")
        tun = engine.tunnels[0].spec
        t = 1.8
        while t <= 5.2:
            cx, cy = tun.sample_at_time(t)
            engine.update(
                {
                    "left": main.FingerState(cx, cy, True, True),
                    "right": main.FingerState(0.75, 0.50, True, True),
                },
                100.0 + t,
            )
            t += 1.0 / 60.0
        self.assertEqual(engine.tunnels[0].judge, "clean")

    def test_tunnel_edge_skimming_yields_near(self) -> None:
        engine = _make_tunnel_engine(side="left")
        tun = engine.tunnels[0].spec
        rx, _ = main.SlalomGameEngine.get_radii_for_width(tun.width)
        t = 1.8
        while t <= 5.2:
            cx, cy = tun.sample_at_time(t)
            engine.update(
                {
                    "left": main.FingerState(cx + rx * 0.82, cy, True, True),
                    "right": main.FingerState(0.75, 0.50, True, True),
                },
                100.0 + t,
            )
            t += 1.0 / 60.0
        self.assertEqual(engine.tunnels[0].judge, "near")
        self.assertTrue(engine.tunnels[0].touched_edge)

    def test_tunnel_brief_exit_and_recovery_yields_near(self) -> None:
        engine = _make_tunnel_engine(side="left")
        tun = engine.tunnels[0].spec
        rx, _ = main.SlalomGameEngine.get_radii_for_width(tun.width)
        t = 1.8
        while t <= 5.2:
            cx, cy = tun.sample_at_time(t)
            # Step slightly outside for 0.10s, then recover immediately
            offset = rx * 1.15 if (3.10 <= t <= 3.20) else 0.0
            engine.update(
                {
                    "left": main.FingerState(cx + offset, cy, True, True),
                    "right": main.FingerState(0.75, 0.50, True, True),
                },
                100.0 + t,
            )
            t += 1.0 / 60.0
        self.assertEqual(engine.tunnels[0].judge, "near")
        self.assertTrue(engine.tunnels[0].had_brief_exit)

    def test_tunnel_severe_midway_exit_triggers_immediate_miss(self) -> None:
        engine = _make_tunnel_engine(side="left")
        tun = engine.tunnels[0].spec
        t = 1.8
        while t <= 3.5:
            cx, cy = tun.sample_at_time(t)
            fx = cx if t < 3.0 else 0.92
            engine.update(
                {
                    "left": main.FingerState(fx, cy, True, True),
                    "right": main.FingerState(0.75, 0.50, True, True),
                },
                100.0 + t,
            )
            t += 1.0 / 60.0
        self.assertEqual(engine.tunnels[0].judge, "miss")
        self.assertEqual(engine.tunnels[0].live_zone, "miss")
        self.assertGreater(engine.miss_flash_until, 0.0)
        self.assertLess(engine.elapsed, tun.end_time)

    def test_tunnel_prolonged_mild_exit_triggers_immediate_miss(self) -> None:
        engine = _make_tunnel_engine(side="left")
        tun = engine.tunnels[0].spec
        rx, _ = main.SlalomGameEngine.get_radii_for_width(tun.width)
        t = 1.8
        while t <= 3.6:
            cx, cy = tun.sample_at_time(t)
            # Mild exit (1.15x) sustained for 0.5s exceeds MAX_OUTSIDE_STREAK_SEC (0.24s)
            fx = cx if t < 3.0 else cx + rx * 1.15
            engine.update(
                {
                    "left": main.FingerState(fx, cy, True, True),
                    "right": main.FingerState(0.75, 0.50, True, True),
                },
                100.0 + t,
            )
            t += 1.0 / 60.0
        self.assertEqual(engine.tunnels[0].judge, "miss")
        self.assertLess(engine.elapsed, tun.end_time)

    def test_tunnel_never_entered_triggers_miss_quickly(self) -> None:
        engine = _make_tunnel_engine(side="left")
        t = 1.8
        while t <= 2.5:
            engine.update(
                {
                    "left": main.FingerState(0.90, 0.10, True, True),
                    "right": main.FingerState(0.75, 0.50, True, True),
                },
                100.0 + t,
            )
            t += 1.0 / 60.0
        self.assertEqual(engine.tunnels[0].judge, "miss")
        self.assertFalse(engine.tunnels[0].entered)

    def test_tunnel_closed_fist_or_lost_hand_midway_triggers_miss(self) -> None:
        # Case 1: fist closed midway
        eng_fist = _make_tunnel_engine(side="left")
        tun = eng_fist.tunnels[0].spec
        t = 1.8
        while t <= 3.5:
            cx, cy = tun.sample_at_time(t)
            eng_fist.update(
                {
                    "left": main.FingerState(cx, cy, active=(t < 3.0), detected=True),
                    "right": main.FingerState(0.75, 0.50, True, True),
                },
                100.0 + t,
            )
            t += 1.0 / 60.0
        self.assertEqual(eng_fist.tunnels[0].judge, "miss")

        # Case 2: hand leaves camera frame midway
        eng_lost = _make_tunnel_engine(side="left")
        t = 1.8
        while t <= 3.5:
            cx, cy = tun.sample_at_time(t)
            eng_lost.update(
                {
                    "left": main.FingerState(cx, cy, active=(t < 3.0), detected=(t < 3.0)),
                    "right": main.FingerState(0.75, 0.50, True, True),
                },
                100.0 + t,
            )
            t += 1.0 / 60.0
        self.assertEqual(eng_lost.tunnels[0].judge, "miss")

    def test_tunnel_finalized_strictly_once(self) -> None:
        engine = _make_tunnel_engine(side="left")
        tun = engine.tunnels[0].spec
        calls: list[str] = []
        orig = engine._finalize_tunnel

        def spy(tun_rt: Any, judge: Any, fx_x: float, fx_y: float, now_perf: float) -> None:
            calls.append(judge)
            orig(tun_rt, judge, fx_x, fx_y, now_perf)

        engine._finalize_tunnel = spy  # type: ignore[method-assign]
        t = 1.8
        while t <= 5.5:
            cx, cy = tun.sample_at_time(t)
            engine.update(
                {
                    "left": main.FingerState(cx, cy, True, True),
                    "right": main.FingerState(0.75, 0.50, True, True),
                },
                100.0 + t,
            )
            t += 1.0 / 60.0
        self.assertEqual(calls, ["clean"])

    def test_hard_both_asymmetric_multitask_sections_clean(self) -> None:
        engine = main.SlalomGameEngine("hard")
        base = engine.start_perf

        # Section 2A (left tunnel + right 3 gates) and Section 2B (right tunnel + left 3 gates)
        left_tun = engine.tunnels[0].spec
        right_tun = engine.tunnels[1].spec
        right_combo = [
            g for g in engine.gates
            if left_tun.start_time <= g.spec.time_sec <= left_tun.end_time and g.spec.right is not None
        ]
        left_combo = [
            g for g in engine.gates
            if right_tun.start_time <= g.spec.time_sec <= right_tun.end_time and g.spec.left is not None
        ]
        self.assertEqual(len(right_combo), 3)
        self.assertEqual(len(left_combo), 3)

        t = 10.8
        while t <= 19.2:
            if t <= 14.8:
                lx, ly = left_tun.sample_at_time(t)
                nr = min(right_combo, key=lambda g: abs(g.spec.time_sec - t)).spec.right
                assert nr is not None
                rx, ry = nr.x, nr.y
            else:
                rx, ry = right_tun.sample_at_time(t)
                nl = min(left_combo, key=lambda g: abs(g.spec.time_sec - t)).spec.left
                assert nl is not None
                lx, ly = nl.x, nl.y
            engine.update(
                {
                    "left": main.FingerState(lx, ly, True, True),
                    "right": main.FingerState(rx, ry, True, True),
                },
                base + t,
            )
            t += 1.0 / 60.0

        self.assertEqual(engine.tunnels[0].judge, "clean")
        self.assertEqual(engine.tunnels[1].judge, "clean")
        for g in right_combo:
            assert g.right is not None
            self.assertEqual(g.right.judge, "clean")
        for g in left_combo:
            assert g.left is not None
            self.assertEqual(g.left.judge, "clean")


if __name__ == "__main__":
    unittest.main()
