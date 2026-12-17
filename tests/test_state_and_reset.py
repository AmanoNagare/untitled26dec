"""Screen states (MENU/PLAYING/RESULT), hover UI, and reset behavior tests."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

import main


def setUpModule() -> None: pygame.init()


def tearDownModule() -> None: pygame.quit()


def _center(btn: main.UIButtonSpec) -> tuple[float, float]:
    rx, ry, rw, rh = btn.rect
    return rx + rw * 0.5, ry + rh * 0.5


class TestStateTransitionsAndReset(unittest.TestCase):
    def test_menu_select_and_start_via_mouse_click(self) -> None:
        engine = main.SlalomGameEngine("normal", "menu")
        hover = main.HoverUIController()
        self.assertEqual(engine.state, "menu")
        btns = main.get_buttons_for_state(engine)
        easy_btn = next(b for b in btns if b.button_id == "stage:easy")
        hit = hover.hit_test(btns, *_center(easy_btn))
        self.assertEqual(hit, "stage:easy")
        main.handle_ui_action(hit, engine, hover, 10.0)
        self.assertEqual((engine.stage.stage_id, engine.state), ("easy", "menu"))

        start_btn = next(b for b in btns if b.button_id == "action:start")
        hit2 = hover.hit_test(btns, *_center(start_btn))
        self.assertEqual(hit2, "action:start")
        main.handle_ui_action(hit2, engine, hover, 11.0)
        self.assertEqual((engine.state, engine.stage.stage_id), ("playing", "easy"))

    def test_hover_1s_triggers_and_inactive_finger_never_triggers(self) -> None:
        engine = main.SlalomGameEngine("normal", "menu")
        hover = main.HoverUIController()
        btns = main.get_buttons_for_state(engine)
        hx, hy = _center(next(b for b in btns if b.button_id == "stage:hard"))

        t = 10.0
        closed = {"left": main.FingerState(hx, hy, False, True), "right": main.FingerState(0, 0, False, False)}
        for _ in range(100):
            self.assertIsNone(hover.update_hover(btns, closed, t))
            t += 1.0 / 60.0
        self.assertEqual(hover.progress.get("stage:hard", 0.0), 0.0)

        active = {"left": main.FingerState(hx, hy, True, True), "right": main.FingerState(0, 0, False, False)}
        trig = None
        for i in range(70):
            trig = hover.update_hover(btns, active, t)
            if i < 55: self.assertIsNone(trig)
            if trig is not None: break
            t += 1.0 / 60.0
        self.assertEqual(trig, "stage:hard")

    def test_hover_decay_and_post_trigger_cooldown(self) -> None:
        engine = main.SlalomGameEngine("normal", "menu")
        hover = main.HoverUIController()
        btns = main.get_buttons_for_state(engine)
        sx, sy = _center(next(b for b in btns if b.button_id == "action:start"))

        t = 20.0
        on_btn = {"left": main.FingerState(sx, sy, True, True), "right": main.FingerState(0, 0, False, False)}
        off_btn = {"left": main.FingerState(0.01, 0.01, True, True), "right": main.FingerState(0, 0, False, False)}
        for _ in range(30):
            hover.update_hover(btns, on_btn, t)
            t += 1.0 / 60.0
        mid_prog = hover.progress["action:start"]
        self.assertGreater(mid_prog, 0.35)
        for _ in range(15):
            hover.update_hover(btns, off_btn, t)
            t += 1.0 / 60.0
        self.assertLess(hover.progress["action:start"], mid_prog)

        hover.clear(t)
        self.assertIsNone(hover.update_hover(btns, on_btn, t + 0.1))
        self.assertEqual(hover.progress["action:start"], 0.0)

    def test_playing_to_result_retry_and_menu_transitions(self) -> None:
        engine = main.SlalomGameEngine("normal", "playing")
        hover = main.HoverUIController()
        t0 = engine.start_perf
        idle = {"left": main.FingerState(0, 0, False, False), "right": main.FingerState(0, 0, False, False)}

        play_btns = main.get_buttons_for_state(engine)
        menu_btn = next(b for b in play_btns if b.button_id == "action:menu")
        self.assertEqual(hover.hit_test(play_btns, *_center(menu_btn)), "action:menu")
        main.handle_ui_action("action:menu", engine, hover, t0 + 2.0)
        self.assertEqual(engine.state, "menu")

        main.handle_ui_action("action:start", engine, hover, t0 + 3.0)
        self.assertEqual(engine.state, "playing")
        engine.update(idle, t0 + 33.5)
        self.assertEqual(engine.state, "result")

        res_btns = main.get_buttons_for_state(engine)
        retry_btn = next(b for b in res_btns if b.button_id == "action:retry")
        self.assertEqual(hover.hit_test(res_btns, *_center(retry_btn)), "action:retry")
        main.handle_ui_action("action:retry", engine, hover, t0 + 35.0)
        self.assertEqual((engine.state, engine.elapsed), ("playing", 0.0))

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
        for i in range(400): engine.update(miss_f, base + i * (1.0 / 30.0))
        self.assertGreater(engine.elapsed, 12.0)
        self.assertGreater(len(engine.trails["left"]), 0)
        self.assertTrue(any(t.judge == "miss" for t in engine.tunnels))

        engine.reset("easy", 500.0)
        self.assertEqual((engine.stage.stage_id, engine.state, engine.elapsed, engine.miss_flash_until), ("easy", "playing", 0.0, 0.0))
        self.assertEqual((len(engine.ripples), len(engine.particles), len(engine.trails["left"]), len(engine.trails["right"])), (0, 0, 0, 0))
        self.assertTrue(all(t.judge == "pending" and not t.entered for t in engine.tunnels))
        self.assertTrue(all((g.left is None or g.left.judge == "pending") and (g.right is None or g.right.judge == "pending") for g in engine.gates))

    def test_negative_clock_delta_clamped_to_zero_elapsed(self) -> None:
        engine = main.SlalomGameEngine("normal")
        engine.reset("normal", 1000.0)
        idle = {"left": main.FingerState(0, 0, False, False), "right": main.FingerState(0, 0, False, False)}
        engine.update(idle, 999.5)
        self.assertEqual((engine.elapsed, engine.state), (0.0, "playing"))

    def test_second_full_run_after_reset_is_identical(self) -> None:
        engine = main.SlalomGameEngine("easy")
        for run_idx in range(2):
            base = 1000.0 + run_idx * 100.0
            engine.reset("easy", base)
            t = 0.0
            while t <= 30.1:
                lx, ly, rx, ry = 0.30, 0.50, 0.70, 0.50
                for tr in engine.tunnels:
                    if tr.spec.start_time - 0.1 <= t <= tr.spec.end_time + 0.1:
                        tx, ty = tr.spec.sample_at_time(t)
                        if tr.spec.side == "left": lx, ly = tx, ty
                        else: rx, ry = tx, ty
                for g in engine.gates:
                    if abs(g.spec.time_sec - t) <= 0.25:
                        if g.spec.left is not None: lx, ly = g.spec.left.x, g.spec.left.y
                        if g.spec.right is not None: rx, ry = g.spec.right.x, g.spec.right.y
                engine.update({"left": main.FingerState(lx, ly, True, True), "right": main.FingerState(rx, ry, True, True)}, base + t)
                t += 1.0 / 60.0
            self.assertEqual(engine.state, "result")
            for g in engine.gates:
                if g.left is not None: self.assertEqual(g.left.judge, "clean")
                if g.right is not None: self.assertEqual(g.right.judge, "clean")
            for tr in engine.tunnels: self.assertEqual(tr.judge, "clean")


if __name__ == "__main__": unittest.main()
