"""Comprehensive presentation-layer baseline tests (widgets, states, course/UI/debug renderers)."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

from untitled26dec.application.engine import SlalomGameEngine
from untitled26dec.domain.models import (
    COLOR_EMERALD, COLOR_LEFT_CYAN, COLOR_RIGHT_MAGENTA, FingerState, GateSideRuntime,
    GateSideSpec, StageMetadata, TunnelRuntime, TunnelSpec, TunnelWaypoint, UIButtonSpec,
)
from untitled26dec.presentation.renderer import SlalomRenderer
from untitled26dec.presentation.states import MenuState, PlayingState, ResultState
from untitled26dec.presentation.widgets import (
    HoverUIController, build_stage_card_buttons, draw_difficulty_dots, draw_minimal_button, draw_stage_card,
)


def setUpModule() -> None:
    pygame.init()
    pygame.font.init()


def tearDownModule() -> None:
    pygame.quit()


class TestPresentationComponents(unittest.TestCase):
    def test_stage_card_grid_layouts_across_counts(self) -> None:
        self.assertEqual(build_stage_card_buttons([], "x"), [])
        for count in (1, 3, 4, 6, 8):
            metas = [StageMetadata(f"s{i}", f"STAGE {i}", "2 GATES", i, COLOR_LEFT_CYAN, i % 4) for i in range(count)]
            btns = build_stage_card_buttons(metas, "s0")
            self.assertEqual(len(btns), count)
            self.assertTrue(btns[0].selected)
            for idx, b1 in enumerate(btns):
                x1, y1, w1, h1 = b1.rect
                self.assertTrue(0.0 <= x1 and x1 + w1 <= 1.0001 and 0.0 <= y1 and y1 + h1 <= 1.0)
                for b2 in btns[idx + 1 :]:
                    x2, y2, w2, h2 = b2.rect
                    sep = (x1 + w1 <= x2) or (x2 + w2 <= x1) or (y1 + h1 <= y2) or (y2 + h2 <= y1)
                    self.assertTrue(sep)

    def test_widget_drawing_variants(self) -> None:
        renderer = SlalomRenderer()
        surf = pygame.Surface((800, 450), pygame.SRCALPHA)
        draw_difficulty_dots(surf, "easy", 20, 20)
        draw_difficulty_dots(surf, "custom_x", 20, 40, accent_color=COLOR_EMERALD, difficulty_level=0)
        draw_difficulty_dots(surf, "custom_x", 20, 60, accent_color=COLOR_EMERALD, difficulty_level=2)
        card = UIButtonSpec("stage:easy", "EASY", (0.2, 0.3, 0.2, 0.2), COLOR_EMERALD, "12 GATES", True, 1)
        draw_stage_card(surf, card, 0.5, (0.25, 0.35), renderer._font, 800, 450)
        card_custom = UIButtonSpec("stage:c", "CUSTOM", (0.5, 0.3, 0.2, 0.2), COLOR_LEFT_CYAN, "1 GATE", False, 0)
        draw_stage_card(surf, card_custom, 0.0, None, renderer._font, 800, 450)
        btn = UIButtonSpec("action:start", "START", (0.35, 0.7, 0.25, 0.1), COLOR_LEFT_CYAN)
        draw_minimal_button(surf, btn, 0.4, (0.4, 0.75), renderer._font, 800, 450, compact=False)
        draw_minimal_button(surf, btn, 0.4, None, renderer._font, 800, 450, compact=True)

    def test_renderer_projection_caching_and_all_note_states(self) -> None:
        renderer = SlalomRenderer()
        _, _, s_far = renderer._project(0.3, 0.5, 5.0, lead_time=2.0)
        _, _, s_mid = renderer._project(0.3, 0.5, 1.0, lead_time=2.0)
        _, _, s_past = renderer._project(0.3, 0.5, -0.2, lead_time=2.0)
        self.assertAlmostEqual(s_far, 0.20, places=5)
        self.assertTrue(0.20 < s_mid < 1.0)
        self.assertGreater(s_past, 1.0)

        # Text cache reuse and 128-entry cap reset
        t1 = renderer._render_text(14, False, "hello", (255, 255, 255))
        t2 = renderer._render_text(14, False, "hello", (255, 255, 255))
        self.assertIs(t1, t2)
        for i in range(130):
            renderer._render_text(14, False, f"item_{i}", (255, 255, 255))
        self.assertLessEqual(len(renderer._text_cache), 128)

        # Gate states: pending, clean, near, miss (shattered)
        surf = pygame.Surface((800, 450), pygame.SRCALPHA)
        spec = GateSideSpec(0.35, 0.50, 0.20)
        for judge in ("pending", "clean", "near", "miss"):
            rt = GateSideRuntime(judge=judge, judged_at=10.0 if judge != "pending" else None)  # type: ignore[arg-type]
            renderer._draw_single_gate(surf, spec, rt, COLOR_LEFT_CYAN, 0.1, 2.0, 10.1, 800, 450)

        # Tunnel styles: clean, near, miss, live_zone clean/outside
        tun_spec = TunnelSpec(0, 2.0, 5.0, "right", 0.2, [TunnelWaypoint(0.0, 0.7, 0.5), TunnelWaypoint(1.0, 0.7, 0.5)])
        for judge, zone in (("pending", "clean"), ("pending", "outside"), ("clean", "clean"), ("near", "near"), ("miss", "miss")):
            tun_rt = TunnelRuntime(spec=tun_spec, judge=judge, live_zone=zone, judged_at=10.0 if judge != "pending" else None)  # type: ignore[arg-type]
            col, fade = renderer._resolve_tunnel_style(tun_rt, COLOR_RIGHT_MAGENTA, -0.5, 2.0, 10.1)
            self.assertEqual(len(col), 3)
            self.assertTrue(0.0 <= fade <= 1.0)

    def test_renderer_effects_vignette_timeline_and_result(self) -> None:
        renderer = SlalomRenderer()
        engine = SlalomGameEngine("normal", initial_state="playing")
        engine._emit_judge_fx(0.3, 0.5, 0.2, "clean", 10.0)
        engine._emit_judge_fx(0.5, 0.5, 0.2, "near", 10.0)
        engine._emit_judge_fx(0.7, 0.5, 0.2, "miss", 10.0)
        assert engine.gates[0].left is not None and engine.gates[0].right is not None
        engine.gates[0].left.judge = "clean"
        engine.gates[0].right.judge = "near"
        engine.tunnels[0].judge = "miss"

        screen = pygame.Surface((800, 450))
        cam_same = np.zeros((450, 800, 3), dtype=np.uint8)
        fingers = {"left": FingerState(0.3, 0.5, True, True), "right": FingerState(0.7, 0.5, False, True)}
        renderer.render(screen, cam_same, engine, fingers, 10.05, fps=60.0)
        renderer.render(screen, None, engine, fingers, 10.50, fps=0.0)

        engine.state = "result"
        renderer.render(screen, cam_same, engine, fingers, 10.60, fps=59.5)

    def test_screen_states_actions_and_keys_edge_cases(self) -> None:
        engine = SlalomGameEngine("normal", initial_state="menu")
        hover = HoverUIController()
        stages = engine.list_available_stages()
        menu, playing, result = MenuState(), PlayingState(), ResultState()

        self.assertTrue(menu.handle_keydown(pygame.K_SPACE, engine, hover, stages, 1.0))
        self.assertEqual(engine.state, "playing")
        playing.handle_action("stage:easy", engine, hover, 2.0)
        self.assertEqual(engine.stage.stage_id, "easy")
        self.assertTrue(playing.handle_keydown(pygame.K_1, engine, hover, stages, 3.0))
        self.assertTrue(playing.handle_keydown(pygame.K_9, engine, hover, stages, 3.1))
        self.assertFalse(playing.handle_keydown(pygame.K_q, engine, hover, stages, 3.2))

        engine.state = "result"
        result.handle_action("stage:hard", engine, hover, 4.0)
        self.assertEqual((engine.state, engine.stage.stage_id), ("playing", "hard"))
        engine.state = "result"
        self.assertTrue(result.handle_keydown(pygame.K_2, engine, hover, stages, 5.0))
        self.assertFalse(result.handle_keydown(pygame.K_q, engine, hover, stages, 5.1))


if __name__ == "__main__":
    unittest.main()
