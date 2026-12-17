"""Headless rendering across states/resolutions, result button layout, and zone boundary pixels."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

import main


def setUpModule() -> None: pygame.init()


def tearDownModule() -> None: pygame.quit()


class TestStateRendering(unittest.TestCase):
    def test_headless_render_all_states_and_resolutions(self) -> None:
        renderer = main.SlalomRenderer()
        engine = main.SlalomGameEngine("hard", "menu")
        fingers = {"left": main.FingerState(0.28, 0.52, True, True), "right": main.FingerState(0.72, 0.52, True, True)}
        for w, h in ((640, 480), (1280, 720), (1920, 1080)):
            surf = pygame.Surface((w, h))
            cam = np.zeros((360, 640, 3), dtype=np.uint8)
            engine.return_to_menu("hard")
            renderer.render(surf, cam, engine, fingers, 1.0, hover_progress={"action:start": 0.5}, fps=60.0)
            engine.start_game("hard", 100.0)
            engine.update(fingers, 101.5)
            renderer.render(surf, cam, engine, fingers, 101.5, fps=60.0)
            engine.update(fingers, 112.2)
            renderer.render(surf, cam, engine, fingers, 112.2, fps=60.0)
            engine.update(fingers, 131.0)
            self.assertEqual(engine.state, "result")
            renderer.render(surf, cam, engine, fingers, 131.0, fps=60.0)
            self.assertEqual(surf.get_size(), (w, h))

    def test_result_buttons_positioned_higher_for_comfortable_hand_reach(self) -> None:
        engine = main.SlalomGameEngine("normal", "playing")
        idle = {"left": main.FingerState(0, 0, False, False), "right": main.FingerState(0, 0, False, False)}
        engine.update(idle, engine.start_perf + engine.stage.duration_sec + 1.0)
        self.assertEqual(engine.state, "result")
        btns = main.get_buttons_for_state(engine)
        retry_btn = next(b for b in btns if b.button_id == "action:retry")
        menu_btn = next(b for b in btns if b.button_id == "action:menu")
        for btn in (retry_btn, menu_btn):
            _, ry, _, rh = btn.rect
            self.assertLessEqual(ry, 0.70)
            self.assertGreaterEqual(ry, 0.60)
            self.assertLessEqual(ry + rh, 0.79)
        self.assertLess(retry_btn.rect[0] + retry_btn.rect[2], menu_btn.rect[0])

    def test_gate_and_tunnel_render_clean_and_near_zone_boundaries(self) -> None:
        renderer = main.SlalomRenderer()
        w, h = 1280, 720
        gate_surf = pygame.Surface((w, h), pygame.SRCALPHA)
        spec = main.GateSideSpec(0.35, 0.50, 0.22)
        side_rt = main.GateSideRuntime()
        rx, _ = main.SlalomGameEngine.get_gate_radii(spec)
        near_finger = main.FingerState(spec.x + rx * 0.80, spec.y, True, True)
        renderer._draw_single_gate(gate_surf, spec, side_rt, main.COLOR_LEFT_CYAN, 0.15, 2.0, 10.0, w, h, near_finger)
        rgb, alpha = pygame.surfarray.array3d(gate_surf), pygame.surfarray.array_alpha(gate_surf)
        visible = alpha > 20
        has_green = bool(np.any(visible & (rgb[:, :, 1] > rgb[:, :, 0] + 60) & (rgb[:, :, 1] > rgb[:, :, 2] + 20)))
        has_amber = bool(np.any(visible & (rgb[:, :, 0] > rgb[:, :, 2] + 120) & (rgb[:, :, 1] > rgb[:, :, 2] + 60)))
        self.assertTrue(has_green, "Expected emerald CLEAN boundary ring on pending gate")
        self.assertTrue(has_amber, "Expected amber NEAR boundary ring on pending gate")

        tun_surf = pygame.Surface((w, h), pygame.SRCALPHA)
        pts = [main.TunnelWaypoint(0.0, 0.68, 0.50), main.TunnelWaypoint(1.0, 0.68, 0.50)]
        tun_rt = main.TunnelRuntime(main.TunnelSpec(0, 2.0, 5.0, "right", 0.22, pts), live_zone="near")
        rings = renderer._sample_tunnel_rings(tun_rt, 2.5, 2.0, 1.0, w, h)
        renderer._draw_tunnel_rings(tun_surf, tun_rt, rings, main.COLOR_RIGHT_MAGENTA, main.COLOR_RIGHT_MAGENTA, -0.5, 2.0)
        trgb, talpha = pygame.surfarray.array3d(tun_surf), pygame.surfarray.array_alpha(tun_surf)
        tvis = talpha > 20
        self.assertTrue(bool(np.any(tvis & (trgb[:, :, 1] > trgb[:, :, 0] + 60) & (trgb[:, :, 1] > trgb[:, :, 2] + 20))))
        self.assertTrue(bool(np.any(tvis & (trgb[:, :, 0] > trgb[:, :, 2] + 120) & (trgb[:, :, 1] > trgb[:, :, 2] + 60))))


if __name__ == "__main__": unittest.main()
