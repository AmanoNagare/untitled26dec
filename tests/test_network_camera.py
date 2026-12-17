"""End-to-end tests for camera_bridge, camera_sender, mobile HTML, and NetworkCameraStream."""

from __future__ import annotations

import json
import sys
import threading
import time
import unittest
import urllib.request
from unittest import mock

import numpy as np

import camera_bridge
import camera_sender
import main
from untitled26dec.infrastructure.camera_bridge_html import render_mobile_sender_html
from untitled26dec.infrastructure.hand_tracker import FrameSource, NetworkCameraStream, open_camera


class TestNetworkCameraBridge(unittest.TestCase):
    def setUp(self) -> None:
        self.server = camera_bridge.create_bridge_server("127.0.0.1", 0)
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
            self.assertEqual((info["status"], info["has_frame"], info["seq"]), ("ok", False, 0))

    def test_latest_frame_buffer_overwrites_without_queue_buildup(self) -> None:
        poster = camera_sender.PersistentFramePoster(self.base_url)
        try:
            last_color = (20, 220, 40)
            for i in range(5):
                color = last_color if i == 4 else (10 + i * 20, 10, 10)
                img = np.full((180, 320, 3), color, dtype=np.uint8)
                self.assertTrue(poster.post_jpeg(camera_sender.encode_frame_jpeg(img, 320, 90)))

            with urllib.request.urlopen(f"{self.base_url}/health") as resp:
                info = json.loads(resp.read().decode("utf-8"))
                self.assertEqual((info["has_frame"], info["seq"]), (True, 5))

            stream = open_camera(self.base_url, 640, 360)
            self.assertIsInstance(stream, FrameSource)
            self.assertIsInstance(stream, NetworkCameraStream)
            assert isinstance(stream, NetworkCameraStream)
            try:
                alive, frame, seq = stream.get_latest()
                self.assertTrue(alive and stream.has_real_frame and seq >= 1)
                self.assertEqual((frame.shape, frame.dtype), ((180, 320, 3), np.uint8))
                b, g, r = (int(v) for v in frame[90, 160])
                self.assertTrue(g > 190 and r < 70)
            finally:
                stream.close()
        finally:
            poster.close()

    def test_network_camera_stream_receives_live_mjpeg_updates_after_connecting_early(self) -> None:
        stream = open_camera(self.base_url, 640, 360)
        self.assertIsNotNone(stream)
        assert isinstance(stream, NetworkCameraStream)
        try:
            self.assertFalse(stream.has_real_frame)
            alive, waiting_frame, seq0 = stream.get_latest()
            self.assertTrue(alive and waiting_frame.ndim == 3)
            poster = camera_sender.PersistentFramePoster(self.base_url)
            try:
                for idx in range(3):
                    dummy = camera_sender.generate_dummy_frame(idx, 640, 360)
                    self.assertTrue(poster.post_jpeg(camera_sender.encode_frame_jpeg(dummy, 640, 75)))
                    time.sleep(0.03)
            finally:
                poster.close()

            deadline = time.perf_counter() + 2.0
            while time.perf_counter() < deadline:
                if stream.has_real_frame and stream.get_latest()[2] > seq0: break
                time.sleep(0.02)

            alive, live_frame, seq1 = stream.get_latest()
            self.assertTrue(alive and stream.has_real_frame and seq1 > seq0)
            self.assertEqual((live_frame.shape, live_frame.dtype), ((360, 640, 3), np.uint8))
        finally:
            stream.close()

    def test_unreachable_network_url_returns_none_gracefully(self) -> None:
        closed_srv = camera_bridge.create_bridge_server("127.0.0.1", 0)
        dead_port = closed_srv.server_address[1]
        closed_srv.server_close()
        self.assertIsNone(open_camera(f"http://127.0.0.1:{dead_port}", 640, 360))

    def test_cli_parse_args_supports_network_cam_flag_and_url(self) -> None:
        with mock.patch.object(sys, "argv", ["main.py", "--network-cam"]):
            args = main.parse_args()
            self.assertEqual((args.network_cam, args.network_url), (True, "http://localhost:8765"))
        with mock.patch.object(sys, "argv", ["main.py", "--camera", "http://192.168.1.50:8765"]):
            self.assertEqual(main.parse_args().camera, "http://192.168.1.50:8765")

    def test_mobile_html_browser_compatibility_improvements(self) -> None:
        html = render_mobile_sender_html(8766, True)
        self.assertNotIn("max: 30", html)
        required = (
            "acquireCameraStream", "AbortController", "wakeLock", "X-Bridge-Token",
            'data-https-port="8766"', 'data-require-token="true"', "no_camera_tunnel.bat",
            'id="debugLog"', "/client-log", "toBlob_timeout", "pingServer", "X-Client-Seq",
            'id="qualityPreset"', '"/control"', "willReadFrequently", "new WebSocket(wsUrl)",
            "if (usedDataUrlFallback",
        )
        for token in required: self.assertIn(token, html)


if __name__ == "__main__": unittest.main()
