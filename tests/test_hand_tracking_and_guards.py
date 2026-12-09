"""Step 1 Baseline Tests: Hand tracking, inactive/crossing guards, crop & downscale."""

from __future__ import annotations

import unittest
from dataclasses import dataclass
from typing import Any

import numpy as np

import main


@dataclass
class _LM:
    x: float
    y: float
    z: float = 0.0


@dataclass
class _Cat:
    category_name: str


@dataclass
class _TasksRes:
    hand_landmarks: list[list[_LM]]
    handedness: list[list[_Cat]]


class _MockTasks:
    def __init__(self, result: _TasksRes) -> None:
        self.result = result
        self.timestamps: list[int] = []

    def detect_for_video(self, mp_image: Any, timestamp_ms: int) -> _TasksRes:
        self.timestamps.append(timestamp_ms)
        return self.result

    def close(self) -> None:
        pass


@dataclass
class _SolCls:
    label: str


@dataclass
class _SolHand:
    classification: list[_SolCls]


@dataclass
class _SolLms:
    landmark: list[_LM]


@dataclass
class _SolRes:
    multi_hand_landmarks: list[_SolLms] | None
    multi_handedness: list[_SolHand] | None


class _MockSolutions:
    def __init__(self, result: _SolRes) -> None:
        self.result = result

    def process(self, rgb: Any) -> _SolRes:
        return self.result

    def close(self) -> None:
        pass


def _hand_lms(tip_x: float, tip_y: float, index_up: bool) -> list[_LM]:
    lms = [_LM(tip_x, tip_y + 0.15) for _ in range(21)]
    lms[6] = _LM(tip_x, tip_y + 0.08 if index_up else tip_y - 0.08)
    lms[8] = _LM(tip_x, tip_y)
    return lms


def _tasks_tracker(res: _TasksRes, smoothing: float = 1.0) -> tuple[main.HandTracker, _MockTasks]:
    mock = _MockTasks(res)
    tr = main.HandTracker.__new__(main.HandTracker)
    tr._smoothing = smoothing
    tr._prev = {}
    tr._backend = "tasks"
    tr._landmarker = mock
    tr._hands = None
    tr._last_ts_ms = -1
    return tr, mock


def _solutions_tracker(res: _SolRes, smoothing: float = 1.0) -> main.HandTracker:
    tr = main.HandTracker.__new__(main.HandTracker)
    tr._smoothing = smoothing
    tr._prev = {}
    tr._backend = "solutions"
    tr._landmarker = None
    tr._hands = _MockSolutions(res)
    tr._last_ts_ms = -1
    return tr


class TestHandTrackingAndGuards(unittest.TestCase):
    def test_closed_fist_sets_active_false(self) -> None:
        res = _TasksRes([_hand_lms(0.30, 0.50, index_up=False)], [[_Cat("Right")]])
        tr, _ = _tasks_tracker(res)
        out = tr.process(np.zeros((360, 640, 3), dtype=np.uint8), 10)
        self.assertTrue(out["left"].detected)
        self.assertFalse(out["left"].active)
        self.assertFalse(out["right"].detected)

    def test_single_hand_tasks_mirror_mapping(self) -> None:
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        tr_l, _ = _tasks_tracker(_TasksRes([_hand_lms(0.25, 0.45, True)], [[_Cat("Right")]]))
        out_l = tr_l.process(frame, 10)
        self.assertTrue(out_l["left"].detected and out_l["left"].active)
        self.assertFalse(out_l["right"].detected)

        tr_r, _ = _tasks_tracker(_TasksRes([_hand_lms(0.75, 0.45, True)], [[_Cat("Left")]]))
        out_r = tr_r.process(frame, 20)
        self.assertTrue(out_r["right"].detected and out_r["right"].active)
        self.assertFalse(out_r["left"].detected)

    def test_single_hand_solutions_mirror_mapping(self) -> None:
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        tr_l = _solutions_tracker(
            _SolRes([_SolLms(_hand_lms(0.25, 0.45, True))], [_SolHand([_SolCls("Left")])])
        )
        out_l = tr_l.process(frame, 10)
        self.assertTrue(out_l["left"].detected and not out_l["right"].detected)

        tr_r = _solutions_tracker(
            _SolRes([_SolLms(_hand_lms(0.75, 0.45, True))], [_SolHand([_SolCls("Right")])])
        )
        out_r = tr_r.process(frame, 20)
        self.assertTrue(out_r["right"].detected and not out_r["left"].detected)

    def test_crossed_hands_assign_leftmost_to_left_and_rightmost_to_right(self) -> None:
        # Even when hands cross (or labels swap/collide), screen-leftmost maps to left, rightmost to right
        res = _TasksRes(
            [_hand_lms(0.70, 0.40, True), _hand_lms(0.30, 0.60, True)],
            [[_Cat("Right")], [_Cat("Left")]],
        )
        tr, _ = _tasks_tracker(res)
        out = tr.process(np.zeros((360, 640, 3), dtype=np.uint8), 10)
        self.assertAlmostEqual(out["left"].x, 0.30, places=4)
        self.assertAlmostEqual(out["left"].y, 0.60, places=4)
        self.assertAlmostEqual(out["right"].x, 0.70, places=4)
        self.assertAlmostEqual(out["right"].y, 0.40, places=4)

    def test_ema_smoothing_and_reset_on_disappearance(self) -> None:
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        res = _TasksRes([_hand_lms(0.20, 0.50, True)], [[_Cat("Right")]])
        tr, mock = _tasks_tracker(res, smoothing=0.5)

        out1 = tr.process(frame, 10)
        self.assertAlmostEqual(out1["left"].x, 0.20, places=4)

        mock.result = _TasksRes([_hand_lms(0.40, 0.50, True)], [[_Cat("Right")]])
        out2 = tr.process(frame, 20)
        self.assertAlmostEqual(out2["left"].x, 0.30, places=4)  # 0.20 + 0.5*(0.40-0.20)

        # Disappear -> clears _prev so reappearance snaps cleanly without dragging from old position
        mock.result = _TasksRes([], [])
        out3 = tr.process(frame, 30)
        self.assertFalse(out3["left"].detected)

        mock.result = _TasksRes([_hand_lms(0.45, 0.50, True)], [[_Cat("Right")]])
        out4 = tr.process(frame, 40)
        self.assertAlmostEqual(out4["left"].x, 0.45, places=4)

    def test_timestamp_monotonic_guard_for_video_mode(self) -> None:
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        tr, mock = _tasks_tracker(_TasksRes([], []))
        tr.process(frame, 100)
        tr.process(frame, 100)  # duplicate timestamp
        tr.process(frame, 95)   # backwards timestamp
        self.assertEqual(mock.timestamps, [100, 101, 102])

    def test_center_crop_cover_all_aspect_ratios(self) -> None:
        self.assertEqual(main.center_crop_cover(np.zeros((480, 640, 3), dtype=np.uint8), 16 / 9).shape, (360, 640, 3))
        self.assertEqual(main.center_crop_cover(np.zeros((1080, 1920, 3), dtype=np.uint8), 4 / 3).shape, (1080, 1440, 3))
        self.assertEqual(main.center_crop_cover(np.zeros((1080, 2520, 3), dtype=np.uint8), 16 / 9).shape, (1080, 1920, 3))
        self.assertEqual(main.center_crop_cover(np.zeros((600, 600, 3), dtype=np.uint8), 16 / 9).shape, (338, 600, 3))
        self.assertEqual(main.center_crop_cover(np.zeros((720, 1280, 3), dtype=np.uint8), 16 / 9).shape, (720, 1280, 3))

    def test_prepare_inference_rgb_caps_width_at_640_without_upscaling(self) -> None:
        tr, _ = _tasks_tracker(_TasksRes([], []))
        self.assertEqual(tr._prepare_inference_rgb(np.zeros((1080, 1920, 3), dtype=np.uint8)).shape, (360, 640, 3))
        self.assertEqual(tr._prepare_inference_rgb(np.zeros((720, 1280, 3), dtype=np.uint8)).shape, (360, 640, 3))
        self.assertEqual(tr._prepare_inference_rgb(np.zeros((360, 640, 3), dtype=np.uint8)).shape, (360, 640, 3))
        self.assertEqual(tr._prepare_inference_rgb(np.zeros((240, 320, 3), dtype=np.uint8)).shape, (240, 320, 3))


if __name__ == "__main__":
    unittest.main()
