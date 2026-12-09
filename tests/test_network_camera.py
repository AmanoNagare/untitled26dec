"""Automated end-to-end tests for camera_bridge, camera_sender, and NetworkCameraStream."""

from __future__ import annotations

import json
import threading
import time
import unittest
import urllib.request

import numpy as np

import camera_bridge
import camera_sender
import main
from untitled26dec.infrastructure.hand_tracker import FrameSource, NetworkCameraStream, open_camera


class TestNetworkCameraBridge(unittest.TestCase):
    def setUp(self) -> None:
        # Bind to port 0 so the OS assigns an unused ephemeral loopback port cleanly.
        self.server = camera_bridge.create_bridge_server(host="127.0.0.1", port=0)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=2.0)

    def test_mobile_html_page_and_health_endpoint(self) -> None:
        with urllib.request.urlopen(f"{self.base_url}/") as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("getUserMedia", html)
            self.assertIn("/frame", html)

        with urllib.request.urlopen(f"{self.base_url}/health") as resp:
            self.assertEqual(resp.status, 200)
            info = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(info["status"], "ok")
            self.assertFalse(info["has_frame"])
            self.assertEqual(info["seq"], 0)

    def test_latest_frame_buffer_overwrites_without_queue_buildup(self) -> None:
        poster = camera_sender.PersistentFramePoster(self.base_url)
        try:
            # Post 5 distinct color frames rapidly; bridge must keep only the newest one
            last_color = (20, 220, 40)  # distinct green in BGR
            for i in range(5):
                color = last_color if i == 4 else (10 + i * 20, 10, 10)
                img = np.full((180, 320, 3), color, dtype=np.uint8)
                jpeg = camera_sender.encode_frame_jpeg(img, max_width=320, quality=90)
                self.assertTrue(poster.post_jpeg(jpeg))

            with urllib.request.urlopen(f"{self.base_url}/health") as resp:
                info = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(info["has_frame"])
                self.assertEqual(info["seq"], 5)

            stream = open_camera(self.base_url, width=640, height=360)
            self.assertIsInstance(stream, FrameSource)
            self.assertIsInstance(stream, NetworkCameraStream)
            assert isinstance(stream, NetworkCameraStream)
            try:
                alive, frame, seq = stream.get_latest()
                self.assertTrue(alive)
                self.assertTrue(stream.has_real_frame)
                self.assertGreaterEqual(seq, 1)
                self.assertEqual(frame.shape, (180, 320, 3))
                self.assertEqual(frame.dtype, np.uint8)
                # Center pixel should closely match the 5th (latest) green frame
                b, g, r = (int(v) for v in frame[90, 160])
                self.assertGreater(g, 190)
                self.assertLess(r, 70)
            finally:
                stream.close()
        finally:
            poster.close()

    def test_network_camera_stream_receives_live_mjpeg_updates_after_connecting_early(self) -> None:
        # Connect Untitled26Dec BEFORE any sender starts sending frames -> should not crash
        stream = open_camera(self.base_url, width=640, height=360)
        self.assertIsNotNone(stream)
        assert isinstance(stream, NetworkCameraStream)
        try:
            self.assertFalse(stream.has_real_frame)
            alive, waiting_frame, seq0 = stream.get_latest()
            self.assertTrue(alive)
            self.assertEqual(waiting_frame.ndim, 3)

            # Now start posting dummy frames -> stream should receive live updates via MJPEG
            poster = camera_sender.PersistentFramePoster(self.base_url)
            try:
                for idx in range(3):
                    dummy = camera_sender.generate_dummy_frame(idx, width=640, height=360)
                    jpeg = camera_sender.encode_frame_jpeg(dummy, max_width=640, quality=75)
                    self.assertTrue(poster.post_jpeg(jpeg))
                    time.sleep(0.03)
            finally:
                poster.close()

            deadline = time.perf_counter() + 2.0
            while time.perf_counter() < deadline:
                if stream.has_real_frame and stream.get_latest()[2] > seq0:
                    break
                time.sleep(0.02)

            alive, live_frame, seq1 = stream.get_latest()
            self.assertTrue(alive)
            self.assertTrue(stream.has_real_frame)
            self.assertGreater(seq1, seq0)
            self.assertEqual(live_frame.shape, (360, 640, 3))
            self.assertEqual(live_frame.dtype, np.uint8)
        finally:
            stream.close()

    def test_unreachable_network_url_returns_none_gracefully(self) -> None:
        # Closed port should fail cleanly without raising unhandled exceptions
        closed_srv = camera_bridge.create_bridge_server(host="127.0.0.1", port=0)
        dead_port = closed_srv.server_address[1]
        closed_srv.server_close()
        self.assertIsNone(open_camera(f"http://127.0.0.1:{dead_port}", 640, 360))

    def test_cli_parse_args_supports_network_cam_flag_and_url(self) -> None:
        import sys
        from unittest import mock

        with mock.patch.object(sys, "argv", ["main.py", "--network-cam"]):
            args = main.parse_args()
            self.assertTrue(args.network_cam)
            self.assertEqual(args.network_url, "http://localhost:8765")

        with mock.patch.object(sys, "argv", ["main.py", "--camera", "http://192.168.1.50:8765"]):
            args = main.parse_args()
            self.assertEqual(args.camera, "http://192.168.1.50:8765")


if __name__ == "__main__":
    unittest.main()
