"""Baseline tests for tunnel wrappers (CloudflareQuickTunnel, LocalhostRunTunnel) and poll-only NetworkCameraStream."""

from __future__ import annotations

import http.client
import io
import threading
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import camera_bridge
import camera_sender
from untitled26dec.infrastructure.camera_sources import NetworkCameraStream


class _FakeSubproc:
    def __init__(self, lines: list[str], exit_code: int | None = None) -> None:
        self.stdout = io.StringIO("\n".join(lines) + "\n")
        self._exit_code = exit_code
        self.terminated = False
        self.killed = False

    def poll(self) -> int | None:
        return self._exit_code

    def terminate(self) -> None:
        self.terminated = True
        self._exit_code = 0

    def kill(self) -> None:
        self.killed = True
        self._exit_code = -9

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        return 0 if self._exit_code is None else self._exit_code


class TestTunnelWrappersAndPollStream(unittest.TestCase):
    def test_cloudflare_quick_tunnel_start_and_stop(self) -> None:
        lines = [
            "INF +--------------------------------------+",
            "INF | https://sample-test-ok.trycloudflare.com |",
            "INF Registered tunnel connection connIndex=0",
        ]
        fake = _FakeSubproc(lines)
        tunnel = camera_bridge.CloudflareQuickTunnel(Path("cloudflared"), verbose_logs=False)
        with mock.patch("subprocess.Popen", return_value=fake), mock.patch.object(
            camera_bridge.CloudflareQuickTunnel, "_wait_for_dns_via_doh", return_value=False
        ):
            url = tunnel.start("http://127.0.0.1:8765", timeout=3.0)
        self.assertEqual(url, "https://sample-test-ok.trycloudflare.com")
        self.assertEqual(tunnel.public_url, url)
        tunnel.stop()
        self.assertTrue(fake.terminated)

    def test_localhost_run_tunnel_start_and_stop(self) -> None:
        lines = ['{"type":"run.localhost.tunnel.registered","data":{"address":"abc123.app.lhr.life"}}']
        fake = _FakeSubproc(lines)
        tunnel = camera_bridge.LocalhostRunTunnel(Path("ssh"), verbose_logs=False)
        with mock.patch("subprocess.Popen", return_value=fake):
            url = tunnel.start(8765, timeout=3.0)
        self.assertEqual(url, "https://abc123.app.lhr.life")
        self.assertEqual(tunnel.public_url, url)
        tunnel.stop()
        self.assertTrue(fake.terminated)

    def test_network_camera_stream_poll_only_endpoint(self) -> None:
        srv = camera_bridge.create_bridge_server("127.0.0.1", 0)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        port = srv.server_address[1]
        try:
            img = np.full((120, 160, 3), (10, 200, 30), dtype=np.uint8)
            jpeg = camera_sender.encode_frame_jpeg(img, 160, 85)
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
            try:
                conn.request("POST", "/frame", body=jpeg, headers={"Content-Type": "image/jpeg"})
                conn.getresponse().read()
            finally:
                conn.close()

            stream = NetworkCameraStream.connect(f"http://127.0.0.1:{port}/frame", timeout=2.0)
            self.assertIsNotNone(stream)
            assert stream is not None
            try:
                alive, frame, seq = stream.get_latest()
                self.assertTrue(alive and stream.has_real_frame and seq >= 1)
                self.assertEqual(frame.shape, (120, 160, 3))
            finally:
                stream.close()
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2.0)


if __name__ == "__main__":
    unittest.main()
