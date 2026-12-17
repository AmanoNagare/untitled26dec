"""Extra baseline tests for camera sources, sender, bridge error paths, WS fragmentation, tunnels, and TLS."""

from __future__ import annotations

import base64
import datetime
import http.client
import json
import socket
import struct
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from cryptography import x509

import camera_bridge
import camera_sender
from untitled26dec.infrastructure.camera_sources import CameraStream, NetworkCameraStream, open_camera
from untitled26dec.infrastructure.hand_tracker import ensure_hand_landmarker_model
from untitled26dec.infrastructure.tls_certs import ensure_self_signed_cert


class _FakeCap:
    def __init__(self, frames: list[np.ndarray]) -> None:
        self._frames = list(frames)
        self.released = False

    def isOpened(self) -> bool:
        return True

    def set(self, prop: int, val: float) -> bool:
        del prop, val
        return True

    def read(self) -> tuple[bool, np.ndarray | None]:
        if self._frames:
            return True, self._frames.pop(0)
        return False, None

    def release(self) -> None:
        self.released = True


class TestInfrastructureAndBridgeExtra(unittest.TestCase):
    def test_camera_stream_and_open_camera_edge_cases(self) -> None:
        f0 = np.zeros((120, 160, 3), dtype=np.uint8)
        f1 = np.ones((120, 160, 3), dtype=np.uint8)
        cap = _FakeCap([f1])
        cs = CameraStream(cap, f0)  # type: ignore[arg-type]
        try:
            cs._thread.join(timeout=1.0)
            alive, frame, seq = cs.get_latest()
            self.assertFalse(alive)
            self.assertGreaterEqual(seq, 2)
            self.assertEqual(frame.shape, (120, 160, 3))
        finally:
            cs.close()
        self.assertTrue(cap.released)
        self.assertIsNone(open_camera("not-a-device", 640, 360))
        with self.assertRaises(ValueError):
            NetworkCameraStream("ftp://invalid")
        self.assertIsNone(NetworkCameraStream._decode_jpeg(b""))
        self.assertIsNone(NetworkCameraStream._decode_jpeg(b"not-jpeg"))

    def test_ensure_hand_landmarker_model_existing_and_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "m.task"
            p.write_bytes(b"ok")
            self.assertEqual(ensure_hand_landmarker_model(p), p)
            missing = Path(tmp) / "dl.task"
            with mock.patch("urllib.request.urlretrieve", side_effect=OSError("offline")):
                with self.assertRaises(RuntimeError):
                    ensure_hand_landmarker_model(missing)
            self.assertFalse(missing.exists())

    def test_camera_sender_helpers_and_dummy_send_loop(self) -> None:
        f0 = camera_sender.generate_dummy_frame(0, 320, 180)
        f5 = camera_sender.generate_dummy_frame(5, 320, 180)
        self.assertEqual(f0.shape, (180, 320, 3))
        self.assertFalse(np.array_equal(f0, f5))
        j_small = camera_sender.encode_frame_jpeg(f0, 160, 70)
        j_same = camera_sender.encode_frame_jpeg(f0, 640, 70)
        self.assertTrue(j_small.startswith(b"\xff\xd8") and j_same.startswith(b"\xff\xd8"))
        with self.assertRaises(ValueError):
            camera_sender.PersistentFramePoster("ftp://bad")

        srv = camera_bridge.create_bridge_server("127.0.0.1", 0)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}"
            poster = camera_sender.PersistentFramePoster(url)
            args = mock.MagicMock(dummy=True, width=320, quality=70, fps=60.0, max_frames=2)
            sent, failed, clean = camera_sender._run_send_loop(args, None, poster)
            poster.close()
            self.assertEqual((sent, failed, clean), (2, 0, True))
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2.0)

    def test_bridge_error_statuses_and_ws_fragmentation(self) -> None:
        srv = camera_bridge.create_bridge_server("127.0.0.1", 0)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        port = srv.server_address[1]
        try:
            for method, path, body in (
                ("GET", "/unknown", b""),
                ("GET", "/ws", b""),
                ("POST", "/unknown", b"x"),
                ("POST", "/client-log", b"not-json"),
                ("POST", "/control", b'{"action":"invalid"}'),
                ("POST", "/frame", b""),
            ):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
                try:
                    conn.request(method, path, body=body, headers={"Content-Length": str(len(body))})
                    resp = conn.getresponse()
                    resp.read()
                    self.assertIn(resp.status, (400, 404))
                finally:
                    conn.close()

            # Fragmented WS binary message (>125 bytes)
            ws_key = base64.b64encode(b"abcdef0123456789").decode("ascii")
            part1, part2 = b"A" * 130, b"B" * 20

            def mk_frame(fin: bool, opcode: int, data: bytes) -> bytes:
                m = b"\x11\x22\x33\x44"
                h = bytearray([(0x80 if fin else 0) | opcode])
                if len(data) < 126: h.append(0x80 | len(data))
                else:
                    h.append(0x80 | 126)
                    h.extend(struct.pack("!H", len(data)))
                h.extend(m)
                return bytes(h) + bytes(b ^ m[i % 4] for i, b in enumerate(data))

            with socket.create_connection(("127.0.0.1", port), timeout=2.0) as sock:
                req = f"GET /ws HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {ws_key}\r\n\r\n"
                sock.sendall(req.encode("ascii"))
                self.assertIn(b"101 Switching Protocols", sock.recv(512))
                sock.sendall(mk_frame(False, 0x2, part1))
                sock.sendall(mk_frame(True, 0x0, part2))
                sock.sendall(mk_frame(True, 0x8, b""))
                sock.recv(16)
            self.assertEqual(srv.frame_buffer.get_latest()[0], part1 + part2)
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=2.0)

    def test_bridge_misc_helpers_and_tls_expiry(self) -> None:
        self.assertEqual(camera_bridge._encode_ws_frame(0x2, b"ab"), b"\x82\x02ab")
        self.assertEqual(len(camera_bridge._encode_ws_frame(0x2, b"x" * 200)), 204)
        self.assertEqual(camera_bridge._append_token_query("https://ex.com/a?k=1", "tok"), "https://ex.com/a?k=1&token=tok")
        self.assertEqual(camera_bridge._append_token_query("https://ex.com", None), "https://ex.com")
        self.assertEqual(camera_bridge.summarize_user_agent(""), "unknown")
        self.assertEqual(camera_bridge.summarize_user_agent("Mozilla/5.0 (Windows NT 10.0) Edg/120"), "Edge/Windows")
        self.assertEqual(camera_bridge.summarize_user_agent("Mozilla/5.0 (Macintosh; Intel Mac OS X) Chrome/120"), "Chrome/macOS")

        stats = camera_bridge.StreamStatsTracker(log_interval_sec=0.0, enabled=False)
        stats.record_frame("client1", 1024)
        stats.record_frame("client1", 2048)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_cf = root / ".tools" / "cloudflared.exe"
            fake_cf.parent.mkdir(parents=True)
            fake_cf.write_bytes(b"exe")
            self.assertEqual(camera_bridge.find_cloudflared_binary(base_dir=root), fake_cf)
            cert_p, _ = ensure_self_signed_cert(root / "certs", extra_ips=["not-an-ip", "192.168.1.5"], validity_days=2)
            c1 = x509.load_pem_x509_certificate(cert_p.read_bytes())
            self.assertLess((c1.not_valid_after_utc - datetime.datetime.now(datetime.timezone.utc)).days, 7)
            ensure_self_signed_cert(root / "certs", extra_ips=["192.168.1.5"], validity_days=30)
            c2 = x509.load_pem_x509_certificate(cert_p.read_bytes())
            self.assertNotEqual(c1.serial_number, c2.serial_number)


if __name__ == "__main__":
    unittest.main()
