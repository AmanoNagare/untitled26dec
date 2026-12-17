"""Tests for frame sequence ordering, /control auto-play lifecycle, and WebSocket binary streaming."""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import socket
import struct
import threading
import time
import unittest

import numpy as np

import camera_bridge
import camera_sender


class _FakeProc:
    def __init__(self, cmd: list[str]) -> None:
        self.cmd, self.pid, self._alive = cmd, 4242, True

    def poll(self) -> int | None: return None if self._alive else 0

    def terminate(self) -> None: self._alive = False

    def kill(self) -> None: self._alive = False

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        self._alive = False
        return 0


class TestBridgeControlAndWebSocket(unittest.TestCase):
    def setUp(self) -> None:
        self.token = "test-session-token-9876"
        self.server = camera_bridge.create_bridge_server("127.0.0.1", 0, access_token=self.token)
        self.port = self.server.server_address[1]
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=2.0)

    def test_out_of_order_pipelined_client_seq_frames_are_ignored(self) -> None:
        buf = camera_bridge.LatestFrameBuffer()
        self.assertEqual(buf.update(b"frame-10", client_session="sessA", client_seq=10), 1)
        self.assertEqual(buf.update(b"frame-08", client_session="sessA", client_seq=8), 1)
        self.assertEqual(buf.get_latest()[0], b"frame-10")
        self.assertEqual(buf.update(b"frame-11", client_session="sessA", client_seq=11), 2)
        self.assertEqual(buf.get_latest()[0], b"frame-11")
        self.assertEqual(buf.update(b"frame-new-1", client_session="sessB", client_seq=1), 3)
        self.assertEqual(buf.get_latest()[0], b"frame-new-1")

    def test_control_endpoint_auto_launches_and_stops_game_and_suppresses_trailing_frame(self) -> None:
        spawned: list[_FakeProc] = []

        def fake_spawn(cmd: list[str]) -> _FakeProc:
            proc = _FakeProc(cmd)
            spawned.append(proc)
            return proc

        controller = camera_bridge.GameProcessController(f"http://127.0.0.1:{self.port}", verbose_logs=False, spawn_fn=fake_spawn)
        self.server.game_controller = controller
        img = np.full((120, 160, 3), (40, 200, 40), dtype=np.uint8)
        jpeg = camera_sender.encode_frame_jpeg(img, 160, 80)
        proxy = {"Host": "demo.trycloudflare.com", "CF-Connecting-IP": "203.0.113.10"}

        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3.0)
        try:
            conn.request("POST", "/control", body=b'{"action":"start"}', headers={**proxy, "Content-Type": "application/json"})
            r0 = conn.getresponse()
            r0.read()
            self.assertEqual((r0.status, len(spawned)), (403, 0))

            auth_json = {**proxy, "X-Bridge-Token": self.token, "Content-Type": "application/json"}
            conn.request("POST", "/control", body=b'{"action":"start"}', headers=auth_json)
            r1 = conn.getresponse()
            info1 = json.loads(r1.read().decode("utf-8"))
            self.assertEqual((r1.status, info1["game_running"], len(spawned)), (200, True, 1))
            self.assertIn("--network-cam", spawned[0].cmd)

            conn.request("POST", "/control", body=b'{"action":"stop"}', headers=auth_json)
            r2 = conn.getresponse()
            info2 = json.loads(r2.read().decode("utf-8"))
            self.assertEqual((r2.status, info2["game_running"], controller.is_running), (200, False, False))

            auth_jpg = {**proxy, "X-Bridge-Token": self.token, "Content-Type": "image/jpeg"}
            conn.request("POST", "/frame", body=jpeg, headers=auth_jpg)
            r3 = conn.getresponse()
            r3.read()
            self.assertEqual((r3.status, controller.is_running, len(spawned)), (204, False, 1))
        finally:
            conn.close()

    def test_websocket_binary_frame_streaming_ping_pong_and_auth(self) -> None:
        mask = b"\x37\xfa\x21\x3d"
        raw = b"\x00\x01\x02hello-jpeg-bytes!"
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(raw))
        self.assertEqual(camera_bridge._unmask_ws_payload(masked, mask), raw)

        def build_client_ws_frame(opcode: int, payload: bytes) -> bytes:
            mkey = b"\x12\x34\x56\x78"
            hdr = bytearray([0x80 | (opcode & 0x0F)])
            n = len(payload)
            if n < 126: hdr.append(0x80 | n)
            elif n < 65536:
                hdr.append(0x80 | 126)
                hdr.extend(struct.pack("!H", n))
            else:
                hdr.append(0x80 | 127)
                hdr.extend(struct.pack("!Q", n))
            hdr.extend(mkey)
            return bytes(hdr) + bytes(b ^ mkey[i % 4] for i, b in enumerate(payload))

        ws_key = base64.b64encode(b"0123456789abcdef").decode("ascii")
        expected_accept = base64.b64encode(hashlib.sha1((ws_key + camera_bridge._WS_GUID).encode("ascii")).digest()).decode("ascii")

        with socket.create_connection(("127.0.0.1", self.port), timeout=3.0) as s_denied:
            req = f"GET /ws HTTP/1.1\r\nHost: demo.trycloudflare.com\r\nCF-Connecting-IP: 203.0.113.10\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {ws_key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            s_denied.sendall(req.encode("ascii"))
            self.assertIn("403", s_denied.recv(512).decode("ascii", errors="replace"))

        img = np.full((120, 160, 3), (220, 40, 20), dtype=np.uint8)
        jpeg = camera_sender.encode_frame_jpeg(img, 160, 85)
        with socket.create_connection(("127.0.0.1", self.port), timeout=3.0) as s_ws:
            req = f"GET /ws?token={self.token} HTTP/1.1\r\nHost: demo.trycloudflare.com\r\nCF-Connecting-IP: 203.0.113.10\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {ws_key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            s_ws.sendall(req.encode("ascii"))
            handshake = s_ws.recv(1024).decode("ascii", errors="replace")
            self.assertIn("101 Switching Protocols", handshake)
            self.assertIn(expected_accept, handshake)

            s_ws.sendall(build_client_ws_frame(0x9, b"hi"))
            self.assertEqual(s_ws.recv(16), b"\x8a\x02hi")
            s_ws.sendall(build_client_ws_frame(0x2, jpeg))
            s_ws.sendall(build_client_ws_frame(0x8, b""))

        deadline = time.perf_counter() + 2.0
        while time.perf_counter() < deadline:
            if self.server.frame_buffer.get_latest()[0] == jpeg: break
            time.sleep(0.02)
        self.assertEqual(self.server.frame_buffer.get_latest()[0], jpeg)


if __name__ == "__main__": unittest.main()
