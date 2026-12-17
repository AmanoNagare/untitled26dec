"""Comprehensive application-layer baseline tests (StageRepository, presets, SlalomGameEngine)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import generate_stages
from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.application.stage_presets import compute_duration_sec
from untitled26dec.application.stage_repository import StageRepository, _parse_accent_color
from untitled26dec.domain.models import COLOR_EMERALD, FingerState


def _write_json(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, indent=2), encoding="utf-8")


class TestApplicationAndPresets(unittest.TestCase):
    def test_parse_accent_color_variants_and_fallbacks(self) -> None:
        self.assertEqual(_parse_accent_color([300, -10, 128], "x"), (255, 0, 128))
        self.assertEqual(_parse_accent_color("#112233", "x"), (17, 34, 51))
        self.assertEqual(_parse_accent_color("AABBCC", "x"), (170, 187, 204))
        self.assertEqual(_parse_accent_color("not-hex", "easy"), COLOR_EMERALD)
        self.assertEqual(_parse_accent_color(["bad", 0, 0], "easy"), COLOR_EMERALD)
        c1 = _parse_accent_color(None, "custom_alpha")
        c2 = _parse_accent_color(None, "custom_alpha")
        self.assertEqual(c1, c2)
        self.assertEqual(len(c1), 3)

    def test_repository_list_and_load_edge_cases(self) -> None:
        missing_repo = StageRepository(Path("__definitely_missing_stages_dir_xyz__"))
        self.assertEqual(missing_repo.list_stages(), [])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Duplicate stage_id across two files + filename != stage_id
            _write_json(root / "a_file.json", {"stage_id": "aliased", "gates": [], "tunnels": []})
            _write_json(root / "b_file.json", {"stage_id": "aliased", "gates": [], "tunnels": []})
            # Invalid files that list_stages must skip cleanly
            _write_json(root / "c_list_root.json", [1, 2, 3])
            _write_json(root / "d_bad_dur.json", {"stage_id": "bad_dur", "duration_sec": -1.0, "gates": []})
            bad_tun = {"start_time": 1.0, "end_time": 2.0, "side": "left", "width": 0.2, "path": [{"t": 0.0, "x": 0.3, "y": 0.5}]}
            _write_json(root / "e_bad_tun.json", {"stage_id": "bad_tun", "gates": [], "tunnels": [bad_tun]})

            repo = StageRepository(root)
            listed = repo.list_stages()
            self.assertEqual([m.stage_id for m in listed], ["aliased"])
            loaded = repo.load("aliased")
            self.assertEqual(loaded.stage_id, "aliased")
            self.assertGreaterEqual(loaded.duration_sec, 2.0)

            with self.assertRaises(ValueError):
                repo.load("c_list_root")

    def test_repository_offset_sec_zero_lead_in_and_short_explicit_duration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gate0 = {"time": 1.0, "left": {"x": 0.3, "y": 0.5, "width": 0.2}, "right": None}
            # offset_sec alias shifts notes & extends too-short explicit duration_sec
            _write_json(root / "offset_case.json", {"stage_id": "offset_case", "offset_sec": 3.0, "duration_sec": 2.0, "gates": [gate0]})
            # explicit lead_in_sec = 0 keeps gate at original time
            _write_json(root / "zero_lead.json", {"stage_id": "zero_lead", "lead_in_sec": 0.0, "gates": [gate0]})

            repo = StageRepository(root)
            s_off = repo.load("offset_case")
            self.assertAlmostEqual(s_off.lead_in_sec, 3.0, places=4)
            self.assertAlmostEqual(s_off.gates[0].time_sec, 4.0, places=4)
            self.assertGreaterEqual(s_off.duration_sec, 6.0)

            s_zero = repo.load("zero_lead")
            self.assertAlmostEqual(s_zero.gates[0].time_sec, 1.0, places=4)
            self.assertAlmostEqual(s_zero.lead_in_sec, 1.0, places=4)

    def test_engine_fallback_stage_trails_and_fx_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gate = {"time": 2.5, "left": {"x": 0.3, "y": 0.5, "width": 0.2}, "right": None}
            _write_json(root / "only_stage.json", {"stage_id": "only_stage", "gates": [gate]})
            repo = StageRepository(root)

            eng = SlalomGameEngine(initial_stage_id="missing_id", initial_state="menu", repository=repo)
            self.assertEqual(eng.stage.stage_id, "only_stage")
            self.assertEqual(eng.lead_in_remaining, 0.0)
            eng.select_stage("only_stage")
            self.assertEqual(eng.state, "menu")

            eng_none = SlalomGameEngine(initial_stage_id=None, initial_state="playing", repository=repo)
            self.assertEqual(eng_none.stage.stage_id, "only_stage")

            # Trails cap at 8 points and decay on inactive/undetected
            active = {"left": FingerState(0.3, 0.5, True, True), "right": FingerState(0.7, 0.5, True, True)}
            t0 = eng_none.start_perf
            for i in range(12):
                eng_none.update(active, t0 + 0.05 * i)
            self.assertEqual(len(eng_none.trails["left"]), 8)

            idle = {"left": FingerState(0.0, 0.0, False, False), "right": FingerState(0.0, 0.0, False, False)}
            eng_none.update(idle, t0 + 0.7)
            self.assertEqual(len(eng_none.trails["left"]), 7)

            # Ripples & particles expire after duration
            eng_none._emit_judge_fx(0.3, 0.5, 0.2, "clean", t0 + 1.0)
            self.assertGreater(len(eng_none.ripples), 0)
            self.assertGreater(len(eng_none.particles), 0)
            eng_none.update(idle, t0 + 2.0)
            self.assertEqual(len(eng_none.ripples), 0)
            self.assertEqual(len(eng_none.particles), 0)

    def test_compute_duration_sec_and_generate_stages_cli(self) -> None:
        self.assertEqual(compute_duration_sec([], [], outro_sec=2.0, min_duration=5.0), 5.0)
        self.assertEqual(compute_duration_sec([{"time": 10.0}], [], outro_sec=1.5), 11.5)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            with mock.patch.object(generate_stages, "STAGES_DIR", out_dir):
                generate_stages.main()
            for name in ("easy.json", "normal.json", "hard.json"):
                self.assertTrue((out_dir / name).is_file())
            repo = StageRepository(out_dir)
            self.assertEqual([s.stage_id for s in repo.list_stages()], ["easy", "normal", "hard"])


if __name__ == "__main__":
    unittest.main()
