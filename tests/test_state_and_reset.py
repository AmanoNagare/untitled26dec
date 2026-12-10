"""Step 1 Baseline Tests: Screen states (MENU/PLAYING/RESULT), hover UI, resets, headless rendering."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np
import pygame

import main


def setUpModule() -> None:
    pygame.init()


def tearDownModule() -> None:
    pygame.quit()


def _center(btn: main.UIButtonSpec) -> tuple[float, float]:
    rx, ry, rw, rh = btn.rect
    return rx + rw * 0.5, ry + rh * 0.5


class TestStateTransitionsAndReset(unittest.TestCase):
    def test_menu_select_and_start_via_mouse_click(self) -> None:
        engine = main.SlalomGameEngine(initial_stage_id="normal", initial_state="menu")
        hover = main.HoverUIController()
        self.assertEqual(engine.state, "menu")

        btns = main.get_buttons_for_state(engine)
        easy_btn = next(b for b in btns if b.button_id == "stage:easy")
        hit = hover.hit_test(btns, *_center(easy_btn))
        self.assertEqual(hit, "stage:easy")
        main.handle_ui_action(hit, engine, hover, 10.0)
        self.assertEqual(engine.stage.stage_id, "easy")
        self.assertEqual(engine.state, "menu")

        start_btn = next(b for b in btns if b.button_id == "action:start")
        hit2 = hover.hit_test(btns, *_center(start_btn))
        self.assertEqual(hit2, "action:start")
        main.handle_ui_action(hit2, engine, hover, 11.0)
        self.assertEqual(engine.state, "playing")
        self.assertEqual(engine.stage.stage_id, "easy")

    def test_hover_1s_triggers_and_inactive_finger_never_triggers(self) -> None:
        engine = main.SlalomGameEngine(initial_stage_id="normal", initial_state="menu")
        hover = main.HoverUIController()
        btns = main.get_buttons_for_state(engine)
        hard_btn = next(b for b in btns if b.button_id == "stage:hard")
        hx, hy = _center(hard_btn)

        t = 10.0
        closed = {
            "left": main.FingerState(hx, hy, active=False, detected=True),
            "right": main.FingerState(0, 0, False, False),
        }
        for _ in range(100):
            self.assertIsNone(hover.update_hover(btns, closed, t))
            t += 1.0 / 60.0
        self.assertEqual(hover.progress.get("stage:hard", 0.0), 0.0)

        active = {
            "left": main.FingerState(hx, hy, active=True, detected=True),
            "right": main.FingerState(0, 0, False, False),
        }
        trig = None
        for i in range(70):
            trig = hover.update_hover(btns, active, t)
            if i < 55:
                self.assertIsNone(trig)
            if trig is not None:
                break
            t += 1.0 / 60.0
        self.assertEqual(trig, "stage:hard")

    def test_hover_decay_and_post_trigger_cooldown(self) -> None:
        engine = main.SlalomGameEngine(initial_stage_id="normal", initial_state="menu")
        hover = main.HoverUIController()
        btns = main.get_buttons_for_state(engine)
        start_btn = next(b for b in btns if b.button_id == "action:start")
        sx, sy = _center(start_btn)

        t = 20.0
        on_btn = {"left": main.FingerState(sx, sy, True, True), "right": main.FingerState(0, 0, False, False)}
        off_btn = {"left": main.FingerState(0.01, 0.01, True, True), "right": main.FingerState(0, 0, False, False)}

        for _ in range(30):  # ~0.5s hover
            hover.update_hover(btns, on_btn, t)
            t += 1.0 / 60.0
        mid_prog = hover.progress["action:start"]
        self.assertGreater(mid_prog, 0.35)

        for _ in range(15):  # move off -> decays
            hover.update_hover(btns, off_btn, t)
            t += 1.0 / 60.0
        self.assertLess(hover.progress["action:start"], mid_prog)

        # Trigger and verify cooldown blocks immediate re-trigger
        hover.clear(t)
        self.assertIsNone(hover.update_hover(btns, on_btn, t + 0.1))
        self.assertEqual(hover.progress["action:start"], 0.0)

    def test_playing_to_result_retry_and_menu_transitions(self) -> None:
        engine = main.SlalomGameEngine(initial_stage_id="normal", initial_state="playing")
        hover = main.HoverUIController()
        t0 = engine.start_perf
        idle = {"left": main.FingerState(0, 0, False, False), "right": main.FingerState(0, 0, False, False)}

        # Playing -> Menu
        play_btns = main.get_buttons_for_state(engine)
        menu_btn = next(b for b in play_btns if b.button_id == "action:menu")
        self.assertEqual(hover.hit_test(play_btns, *_center(menu_btn)), "action:menu")
        main.handle_ui_action("action:menu", engine, hover, t0 + 2.0)
        self.assertEqual(engine.state, "menu")

        # Menu -> Playing -> Result
        main.handle_ui_action("action:start", engine, hover, t0 + 3.0)
        self.assertEqual(engine.state, "playing")
        engine.update(idle, t0 + 33.5)
        self.assertEqual(engine.state, "result")

        # Result -> Retry -> Playing
        res_btns = main.get_buttons_for_state(engine)
        retry_btn = next(b for b in res_btns if b.button_id == "action:retry")
        self.assertEqual(hover.hit_test(res_btns, *_center(retry_btn)), "action:retry")
        main.handle_ui_action("action:retry", engine, hover, t0 + 35.0)
        self.assertEqual(engine.state, "playing")
        self.assertEqual(engine.elapsed, 0.0)

        # Result -> Menu
        engine.update(idle, t0 + 66.0)
        self.assertEqual(engine.state, "result")
        res_menu = next(b for b in main.get_buttons_for_state(engine) if b.button_id == "action:menu")
        self.assertEqual(hover.hit_test(main.get_buttons_for_state(engine), *_center(res_menu)), "action:menu")
        main.handle_ui_action("action:menu", engine, hover, t0 + 67.0)
        self.assertEqual(engine.state, "menu")

    def test_mid_play_retry_and_stage_switch_clears_all_state(self) -> None:
        engine = main.SlalomGameEngine("hard")
        base = engine.start_perf
        miss_f = {"left": main.FingerState(0.01, 0.01, True, True), "right": main.FingerState(0.99, 0.01, True, True)}
        for i in range(400):
            engine.update(miss_f, base + i * (1.0 / 30.0))

        self.assertGreater(engine.elapsed, 12.0)
        self.assertGreater(len(engine.trails["left"]), 0)
        self.assertTrue(any(t.judge == "miss" for t in engine.tunnels))

        engine.reset("easy", now_perf=500.0)
        self.assertEqual(engine.stage.stage_id, "easy")
        self.assertEqual(engine.state, "playing")
        self.assertEqual(engine.elapsed, 0.0)
        self.assertEqual(len(engine.ripples), 0)
        self.assertEqual(len(engine.particles), 0)
        self.assertEqual(len(engine.trails["left"]), 0)
        self.assertEqual(len(engine.trails["right"]), 0)
        self.assertEqual(engine.miss_flash_until, 0.0)
        self.assertTrue(all(t.judge == "pending" and not t.entered for t in engine.tunnels))
        self.assertTrue(
            all(
                (g.left is None or g.left.judge == "pending")
                and (g.right is None or g.right.judge == "pending")
                for g in engine.gates
            )
        )

    def test_negative_clock_delta_clamped_to_zero_elapsed(self) -> None:
        engine = main.SlalomGameEngine("normal")
        engine.reset("normal", now_perf=1000.0)
        idle = {"left": main.FingerState(0, 0, False, False), "right": main.FingerState(0, 0, False, False)}
        engine.update(idle, 999.5)
        self.assertEqual(engine.elapsed, 0.0)
        self.assertEqual(engine.state, "playing")

    def test_second_full_run_after_reset_is_identical(self) -> None:
        engine = main.SlalomGameEngine("easy")
        for run_idx in range(2):
            base = 1000.0 + run_idx * 100.0
            engine.reset("easy", now_perf=base)
            t = 0.0
            while t <= 30.1:
                # Hit everything perfectly
                lx, ly, rx, ry = 0.30, 0.50, 0.70, 0.50
                for tr in engine.tunnels:
                    if tr.spec.start_time - 0.1 <= t <= tr.spec.end_time + 0.1:
                        tx, ty = tr.spec.sample_at_time(t)
                        if tr.spec.side == "left":
                            lx, ly = tx, ty
                        else:
                            rx, ry = tx, ty
                for g in engine.gates:
                    if abs(g.spec.time_sec - t) <= 0.25:
                        if g.spec.left is not None:
                            lx, ly = g.spec.left.x, g.spec.left.y
                        if g.spec.right is not None:
                            rx, ry = g.spec.right.x, g.spec.right.y
                engine.update(
                    {"left": main.FingerState(lx, ly, True, True), "right": main.FingerState(rx, ry, True, True)},
                    base + t,
                )
                t += 1.0 / 60.0

            self.assertEqual(engine.state, "result")
            for g in engine.gates:
                if g.left is not None:
                    self.assertEqual(g.left.judge, "clean")
                if g.right is not None:
                    self.assertEqual(g.right.judge, "clean")
            for tr in engine.tunnels:
                self.assertEqual(tr.judge, "clean")

    def test_headless_render_all_states_and_resolutions(self) -> None:
        renderer = main.SlalomRenderer()
        engine = main.SlalomGameEngine("hard", initial_state="menu")
        fingers = {
            "left": main.FingerState(0.28, 0.52, True, True),
            "right": main.FingerState(0.72, 0.52, True, True),
        }
        for w, h in ((640, 480), (1280, 720), (1920, 1080)):
            surf = pygame.Surface((w, h))
            cam = np.zeros((360, 640, 3), dtype=np.uint8)

            engine.return_to_menu("hard")
            renderer.render(surf, cam, engine, fingers, 1.0, hover_progress={"action:start": 0.5}, fps=60.0)

            engine.start_game("hard", now_perf=100.0)
            engine.update(fingers, 101.5)  # approaching gate with center-expanding fill
            renderer.render(surf, cam, engine, fingers, 101.5, fps=60.0)

            engine.update(fingers, 112.2)  # inside multitask tunnel + gate
            renderer.render(surf, cam, engine, fingers, 112.2, fps=60.0)

            engine.update(fingers, 131.0)  # result panel
            self.assertEqual(engine.state, "result")
            renderer.render(surf, cam, engine, fingers, 131.0, fps=60.0)
            self.assertEqual(surf.get_size(), (w, h))

    def test_result_buttons_positioned_higher_for_comfortable_hand_reach(self) -> None:
        engine = main.SlalomGameEngine("normal", initial_state="playing")
        idle = {"left": main.FingerState(0, 0, False, False), "right": main.FingerState(0, 0, False, False)}
        engine.update(idle, engine.start_perf + engine.stage.duration_sec + 1.0)
        self.assertEqual(engine.state, "result")

        btns = main.get_buttons_for_state(engine)
        retry_btn = next(b for b in btns if b.button_id == "action:retry")
        menu_btn = next(b for b in btns if b.button_id == "action:menu")

        for btn in (retry_btn, menu_btn):
            _, ry, _, rh = btn.rect
            # Placed comfortably higher than the old 0.775 bottom placement and within the panel (<= 0.79)
            self.assertLessEqual(ry, 0.70)
            self.assertGreaterEqual(ry, 0.60)
            self.assertLessEqual(ry + rh, 0.79)
        # RETRY and MENU must remain horizontally non-overlapping
        self.assertLess(retry_btn.rect[0] + retry_btn.rect[2], menu_btn.rect[0])

    def test_gate_and_tunnel_render_clean_and_near_zone_boundaries(self) -> None:
        renderer = main.SlalomRenderer()
        w, h = 1280, 720

        # 1) Approaching gate renders both emerald (CLEAN) and amber (NEAR) boundary pixels
        gate_surf = pygame.Surface((w, h), pygame.SRCALPHA)
        spec = main.GateSideSpec(x=0.35, y=0.50, width=0.22)
        side_rt = main.GateSideRuntime()
        # Finger positioned in the orange (NEAR) ring (~0.80 normalized distance)
        rx, _ = main.SlalomGameEngine.get_gate_radii(spec)
        near_finger = main.FingerState(spec.x + rx * 0.80, spec.y, active=True, detected=True)
        renderer._draw_single_gate(
            gate_surf,
            spec,
            side_rt,
            main.COLOR_LEFT_CYAN,
            dt=0.15,
            lead_time=2.0,
            now_perf=10.0,
            w=w,
            h=h,
            finger=near_finger,
        )
        rgb = pygame.surfarray.array3d(gate_surf)
        alpha = pygame.surfarray.array_alpha(gate_surf)
        visible = alpha > 20
        # Emerald pixels have strong G > R + 60 and G > B + 20; Amber pixels have strong R > B + 120 and G > B + 60
        has_green = bool(np.any(visible & (rgb[:, :, 1] > rgb[:, :, 0] + 60) & (rgb[:, :, 1] > rgb[:, :, 2] + 20)))
        has_amber = bool(np.any(visible & (rgb[:, :, 0] > rgb[:, :, 2] + 120) & (rgb[:, :, 1] > rgb[:, :, 2] + 60)))
        self.assertTrue(has_green, "Expected emerald CLEAN boundary ring on pending gate")
        self.assertTrue(has_amber, "Expected amber NEAR boundary ring on pending gate")

        # 2) Pending tunnel front ring renders both emerald and amber boundary pixels
        tun_surf = pygame.Surface((w, h), pygame.SRCALPHA)
        tun_spec = main.TunnelSpec(
            index=0,
            start_time=2.0,
            end_time=5.0,
            side="right",
            width=0.22,
            path=[main.TunnelWaypoint(0.0, 0.68, 0.50), main.TunnelWaypoint(1.0, 0.68, 0.50)],
        )
        tun_rt = main.TunnelRuntime(spec=tun_spec, live_zone="near")
        rings = renderer._sample_tunnel_rings(tun_rt, elapsed=2.5, lead_time=2.0, fade=1.0, w=w, h=h)
        renderer._draw_tunnel_rings(
            tun_surf,
            tun_rt,
            rings,
            main.COLOR_RIGHT_MAGENTA,
            main.COLOR_RIGHT_MAGENTA,
            dt_start=-0.5,
            lead_time=2.0,
        )
        trgb = pygame.surfarray.array3d(tun_surf)
        talpha = pygame.surfarray.array_alpha(tun_surf)
        tvis = talpha > 20
        self.assertTrue(
            bool(np.any(tvis & (trgb[:, :, 1] > trgb[:, :, 0] + 60) & (trgb[:, :, 1] > trgb[:, :, 2] + 20))),
            "Expected emerald CLEAN boundary ring on tunnel front",
        )
        self.assertTrue(
            bool(np.any(tvis & (trgb[:, :, 0] > trgb[:, :, 2] + 120) & (trgb[:, :, 1] > trgb[:, :, 2] + 60))),
            "Expected amber NEAR boundary ring on tunnel front",
        )


if __name__ == "__main__":
    unittest.main()
