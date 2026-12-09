"""Tests for Step 2 (dynamic stage discovery / OCP) and Step 3 (OOP patterns & layer boundaries)."""

from __future__ import annotations

import ast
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
from untitled26dec.presentation.states import MenuState, PlayingState, ResultState, get_screen_state
from untitled26dec.presentation.widgets import HoverUIController


def setUpModule() -> None:
    pygame.init()


def tearDownModule() -> None:
    pygame.quit()


def _write_stage(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


class TestDynamicStagesAndArchitecture(unittest.TestCase):
    def _create_temp_stages_dir(self, tmp: str) -> Path:
        root = Path(tmp)
        # Standard 3 stages without optional metadata (backward compatibility check)
        for sid, width in (("easy", 0.24), ("normal", 0.18), ("hard", 0.13)):
            _write_stage(
                root / f"{sid}.json",
                {
                    "stage_id": sid,
                    "duration_sec": 8.0,
                    "lead_time_sec": 1.8,
                    "gates": [
                        {
                            "time": 2.0,
                            "left": {"x": 0.30, "y": 0.50, "width": width},
                            "right": {"x": 0.70, "y": 0.50, "width": width},
                        }
                    ],
                    "tunnels": [],
                },
            )

        # New stage 1: extra_01.json with NO optional metadata (auto-fallback from filename/id)
        _write_stage(
            root / "extra_01.json",
            {
                "stage_id": "extra_01",
                "duration_sec": 6.0,
                "gates": [
                    {"time": 1.5, "left": {"x": 0.28, "y": 0.52, "width": 0.16}, "right": None}
                ],
                "tunnels": [
                    {
                        "start_time": 2.5,
                        "end_time": 4.5,
                        "side": "right",
                        "width": 0.18,
                        "path": [{"t": 0.0, "x": 0.72, "y": 0.50}, {"t": 1.0, "x": 0.72, "y": 0.50}],
                    }
                ],
            },
        )

        # New stage 2: custom_boss.json WITH custom title, order, hex accent_color, difficulty_level
        _write_stage(
            root / "custom_boss.json",
            {
                "stage_id": "custom_boss",
                "title": "BOSS RUSH",
                "subtitle": "CUSTOM CHALLENGE",
                "order": 5,
                "accent_color": "#FF55CC",
                "difficulty_level": 3,
                "duration_sec": 5.0,
                "lead_time_sec": 1.9,
                "gates": [
                    {"time": 1.8, "left": {"x": 0.30, "y": 0.50, "width": 0.14}, "right": None}
                ],
                "tunnels": [],
            },
        )
        return root

    def test_dynamic_stage_discovery_metadata_priority_and_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stages_dir = self._create_temp_stages_dir(tmp)
            # Also drop a corrupt JSON to verify list_stages skips it gracefully
            (stages_dir / "corrupt_ignore.json").write_text("{broken", encoding="utf-8")

            repo = StageRepository(stages_dir)
            stages = repo.list_stages()
            ids = [s.stage_id for s in stages]

            # custom_boss has order=5 -> first; easy(10), normal(20), hard(30), extra_01(default 100)
            self.assertEqual(ids, ["custom_boss", "easy", "normal", "hard", "extra_01"])

            boss = stages[0]
            self.assertEqual(boss.title, "BOSS RUSH")
            self.assertEqual(boss.subtitle, "CUSTOM CHALLENGE")
            self.assertEqual(boss.accent_color, (255, 85, 204))
            self.assertEqual(boss.difficulty_level, 3)

            extra = stages[-1]
            self.assertEqual(extra.title, "EXTRA 01")
            self.assertEqual(extra.subtitle, "1 GATE  ·  1 TUNNEL")
            self.assertEqual(extra.order, 100)
            self.assertEqual(len(extra.accent_color), 3)

    def test_custom_stage_menu_cards_play_and_result_without_code_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stages_dir = self._create_temp_stages_dir(tmp)
            repo = StageRepository(stages_dir)
            stages = repo.list_stages()
            engine = SlalomGameEngine(initial_stage_id="normal", initial_state="menu", repository=repo)
            hover = HoverUIController()
            renderer = SlalomRenderer()

            menu_state = get_screen_state("menu")
            buttons = menu_state.get_buttons(engine, stages)
            stage_btns = [b for b in buttons if b.button_id.startswith("stage:")]
            self.assertEqual(len(stage_btns), 5)

            # Ensure dynamically laid-out cards do not overlap each other or START button
            start_btn = next(b for b in buttons if b.button_id == "action:start")
            for i, b1 in enumerate(stage_btns):
                x1, y1, w1, h1 = b1.rect
                self.assertLessEqual(y1 + h1, start_btn.rect[1] + 1e-6)
                for b2 in stage_btns[i + 1 :]:
                    x2, y2, w2, h2 = b2.rect
                    separated = (x1 + w1 <= x2) or (x2 + w2 <= x1) or (y1 + h1 <= y2) or (y2 + h2 <= y1)
                    self.assertTrue(separated, f"Overlapping dynamic cards: {b1.button_id} & {b2.button_id}")

            # Select extra_01 and start playing
            menu_state.handle_action("stage:extra_01", engine, hover, 10.0)
            self.assertEqual(engine.stage.stage_id, "extra_01")
            menu_state.handle_action("action:start", engine, hover, 11.0)
            self.assertEqual(engine.state, "playing")

            # Play extra_01 to completion
            t = 0.0
            while t <= 6.2:
                engine.update(
                    {
                        "left": FingerState(0.28, 0.52, True, True),
                        "right": FingerState(0.72, 0.50, True, True),
                    },
                    11.0 + t,
                )
                t += 1.0 / 60.0

            self.assertEqual(engine.state, "result")
            assert engine.gates[0].left is not None
            self.assertEqual(engine.gates[0].left.judge, "clean")
            self.assertEqual(engine.tunnels[0].judge, "clean")

            # Domain events emitted cleanly for both gate and tunnel
            self.assertEqual([e.note_kind for e in engine.events], ["gate", "tunnel"])
            self.assertTrue(all(e.judge == "clean" for e in engine.events))

            # Render menu and result for custom stage without errors
            surf = pygame.Surface((1280, 720))
            cam = np.zeros((360, 640, 3), dtype=np.uint8)
            fingers = {"left": FingerState(0.3, 0.5, True, True), "right": FingerState(0.7, 0.5, True, True)}
            renderer.render(surf, cam, engine, fingers, 20.0, fps=60.0)
            engine.return_to_menu()
            renderer.render(surf, cam, engine, fingers, 21.0, buttons=menu_state.get_buttons(engine, stages), fps=60.0)

    def test_state_pattern_keydown_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = StageRepository(self._create_temp_stages_dir(tmp))
            stages = repo.list_stages()
            engine = SlalomGameEngine("normal", initial_state="menu", repository=repo)
            hover = HoverUIController()

            menu = MenuState()
            playing = PlayingState()
            result = ResultState()

            # Number key 5 selects 5th dynamic stage (extra_01)
            self.assertTrue(menu.handle_keydown(pygame.K_5, engine, hover, stages, 1.0))
            self.assertEqual(engine.stage.stage_id, "extra_01")

            # Enter starts playing
            self.assertTrue(menu.handle_keydown(pygame.K_RETURN, engine, hover, stages, 2.0))
            self.assertEqual(engine.state, "playing")

            # R retries during playing
            self.assertTrue(playing.handle_keydown(pygame.K_r, engine, hover, stages, 4.0))
            self.assertEqual(engine.elapsed, 0.0)

            # Esc from playing returns to menu; Esc from menu quits
            self.assertTrue(playing.handle_keydown(pygame.K_ESCAPE, engine, hover, stages, 5.0))
            self.assertEqual(engine.state, "menu")
            self.assertFalse(menu.handle_keydown(pygame.K_ESCAPE, engine, hover, stages, 6.0))

            # Result state R retries and Esc returns to menu
            engine.state = "result"
            self.assertTrue(result.handle_keydown(pygame.K_r, engine, hover, stages, 7.0))
            self.assertEqual(engine.state, "playing")
            engine.state = "result"
            self.assertTrue(result.handle_keydown(pygame.K_ESCAPE, engine, hover, stages, 8.0))
            self.assertEqual(engine.state, "menu")

    def test_domain_and_application_layers_have_no_pygame_or_cv2_imports(self) -> None:
        base = Path(__file__).resolve().parents[1] / "untitled26dec"
        forbidden = {"pygame", "cv2", "mediapipe"}
        for layer in ("domain", "application"):
            for py_file in (base / layer).glob("*.py"):
                tree = ast.parse(py_file.read_text(encoding="utf-8"))
                imported: set[str] = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        imported.update(alias.name.split(".")[0] for alias in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        imported.add(node.module.split(".")[0])
                overlap = imported & forbidden
                self.assertEqual(
                    overlap,
                    set(),
                    f"Layer purity violation in {py_file.name}: imports {overlap}",
                )


if __name__ == "__main__":
    unittest.main()
