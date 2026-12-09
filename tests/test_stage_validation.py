"""Step 1 Baseline Tests: Stage JSON integrity, full simulation, and malformed input handling."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import generate_stages
import main


class TestStageValidation(unittest.TestCase):
    def test_all_builtin_stages_exist_and_have_valid_timing_and_lead_time(self) -> None:
        for sid in main.STAGE_ORDER:
            path = Path(main.STAGES_DIR) / f"{sid}.json"
            self.assertTrue(path.exists(), f"Missing {path}")
            stage = main.load_stage(sid)
            self.assertEqual(stage.stage_id, sid)
            self.assertEqual(stage.duration_sec, 30.0)
            self.assertGreaterEqual(stage.lead_time_sec, 1.8)
            self.assertGreater(len(stage.gates), 0)
            self.assertGreater(len(stage.tunnels), 0)

            prev_t = 0.0
            for g in stage.gates:
                self.assertGreater(g.time_sec, prev_t)
                self.assertLess(g.time_sec + main.SlalomGameEngine.JUDGE_WINDOW_SEC, stage.duration_sec)
                prev_t = g.time_sec

            for tun in stage.tunnels:
                self.assertGreater(tun.end_time, tun.start_time)
                self.assertLess(tun.end_time, stage.duration_sec)

    def test_all_builtin_stages_bounds_and_non_overlap(self) -> None:
        for sid in main.STAGE_ORDER:
            stage = main.load_stage(sid)
            for g in stage.gates:
                self.assertTrue(g.left is not None or g.right is not None)
                for side in (g.left, g.right):
                    if side is None:
                        continue
                    rx, ry = main.SlalomGameEngine.get_gate_radii(side)
                    self.assertGreaterEqual(side.x - rx, 0.0)
                    self.assertLessEqual(side.x + rx, 1.0)
                    self.assertGreaterEqual(side.y - ry, 0.0)
                    self.assertLessEqual(side.y + ry, 1.0)
                if g.left is not None and g.right is not None:
                    self.assertGreater(g.right.x - g.right.width * 0.5, g.left.x + g.left.width * 0.5)

            for tun in stage.tunnels:
                rx, ry = main.SlalomGameEngine.get_radii_for_width(tun.width)
                for i in range(21):
                    x, y = tun.sample(i / 20.0)
                    self.assertGreaterEqual(x - rx, 0.0)
                    self.assertLessEqual(x + rx, 1.0)
                    self.assertGreaterEqual(y - ry, 0.0)
                    self.assertLessEqual(y + ry, 1.0)

    def test_all_builtin_stages_30s_full_simulation_left_clean_right_miss(self) -> None:
        for sid in main.STAGE_ORDER:
            engine = main.SlalomGameEngine(sid)
            base = engine.start_perf
            t = 0.0
            while t <= 30.1:
                lx, ly = 0.30, 0.50
                active_lt = [
                    tr.spec for tr in engine.tunnels
                    if tr.spec.side == "left" and tr.spec.start_time - 0.1 <= t <= tr.spec.end_time + 0.1
                ]
                if active_lt:
                    lx, ly = active_lt[0].sample_at_time(t)
                else:
                    lg = [g.spec for g in engine.gates if g.spec.left is not None]
                    if lg:
                        nearest = min(lg, key=lambda g: abs(g.time_sec - t))
                        assert nearest.left is not None
                        lx, ly = nearest.left.x, nearest.left.y

                engine.update(
                    {"left": main.FingerState(lx, ly, True, True), "right": main.FingerState(0.99, 0.01, True, True)},
                    base + t,
                )
                t += 1.0 / 60.0

            self.assertEqual(engine.state, "result")
            for g in engine.gates:
                if g.left is not None:
                    self.assertEqual(g.left.judge, "clean")
                if g.right is not None:
                    self.assertEqual(g.right.judge, "miss")
            for tr in engine.tunnels:
                self.assertEqual(tr.judge, "clean" if tr.spec.side == "left" else "miss")

    def test_missing_stage_raises_file_not_found(self) -> None:
        with self.assertRaises(FileNotFoundError):
            main.load_stage("nonexistent_stage_xyz_999")

    def test_corrupt_json_raises_decode_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "broken.json"
            bad.write_text("{not valid json", encoding="utf-8")
            with mock.patch.object(main, "STAGES_DIR", Path(tmp)):
                with self.assertRaises(json.JSONDecodeError):
                    main.load_stage("broken")

    def test_missing_required_fields_raises_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Missing 'time' in gate entry
            bad_gate = Path(tmp) / "missing_time.json"
            bad_gate.write_text(
                json.dumps({"stage_id": "missing_time", "duration_sec": 30.0, "gates": [{"left": {"x": 0.3, "y": 0.5, "width": 0.2}}]}),
                encoding="utf-8",
            )
            # Missing 'path' in tunnel entry
            bad_tun = Path(tmp) / "missing_path.json"
            bad_tun.write_text(
                json.dumps({"stage_id": "missing_path", "duration_sec": 30.0, "gates": [], "tunnels": [{"start_time": 1.0, "end_time": 3.0, "side": "left", "width": 0.2}]}),
                encoding="utf-8",
            )
            with mock.patch.object(main, "STAGES_DIR", Path(tmp)):
                with self.assertRaises((KeyError, ValueError)):
                    main.load_stage("missing_time")
                with self.assertRaises((KeyError, ValueError)):
                    main.load_stage("missing_path")

    def test_generator_helpers_reject_invalid_inputs_and_clamp_extremes(self) -> None:
        with self.assertRaises(ValueError):
            generate_stages.make_gate(2.0)  # neither side provided
        with self.assertRaises(ValueError):
            generate_stages.make_tunnel(5.0, 5.0, "left", 0.2, [(0.0, 0.3, 0.5), (1.0, 0.3, 0.5)])
        with self.assertRaises(ValueError):
            generate_stages.make_tunnel(2.0, 4.0, "left", 0.2, [(0.0, 0.3, 0.5)])

        clamped = generate_stages.make_gate(3.0, -0.5, -0.2, 0.51, 1.5, 0.24)
        self.assertGreaterEqual(clamped["left"]["x"] - 0.12, 0.0)
        self.assertLessEqual(clamped["right"]["x"] + 0.12, 1.0)
        self.assertGreaterEqual(clamped["left"]["y"], 0.17)
        self.assertLessEqual(clamped["right"]["y"], 0.83)
        self.assertGreaterEqual(clamped["right"]["x"] - clamped["left"]["x"], 0.28)


if __name__ == "__main__":
    unittest.main()
