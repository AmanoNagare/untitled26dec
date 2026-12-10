"""Automated end-to-end tests for camera_bridge, camera_sender, and NetworkCameraStream."""

from __future__ import annotations

import base64
import hashlib
import http.client
import ipaddress
import json
import socket
import ssl
import struct
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from cryptography import x509
import numpy as np

import camera_bridge
import camera_sender
import main
from untitled26dec.infrastructure.camera_bridge_html import render_mobile_sender_html
from untitled26dec.infrastructure.hand_tracker import FrameSource, NetworkCameraStream, open_camera
from untitled26dec.infrastructure.terminal_qr import render_terminal_qr
from untitled26dec.infrastructure.tls_certs import ensure_self_signed_cert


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

    def test_mobile_html_browser_compatibility_improvements(self) -> None:
        html = render_mobile_sender_html(https_port=8766, require_token=True)
        # Strict max: 30 frameRate constraint must not be present (breaks Firefox/mobile sensors)
        self.assertNotIn("max: 30", html)
        self.assertIn("acquireCameraStream", html)
        self.assertIn("AbortController", html)
        self.assertIn("wakeLock", html)
        self.assertIn("X-Bridge-Token", html)
        self.assertIn('data-https-port="8766"', html)
        self.assertIn('data-require-token="true"', html)
        self.assertIn("no_camera_tunnel.bat", html)
        self.assertIn('id="debugLog"', html)
        self.assertIn("/client-log", html)
        self.assertIn("toBlob_timeout", html)
        self.assertIn("pingServer", html)
        self.assertIn("X-Client-Seq", html)
        self.assertIn('id="qualityPreset"', html)
        self.assertIn('"/control"', html)
        self.assertIn("willReadFrequently", html)
        self.assertIn("new WebSocket(wsUrl)", html)
        self.assertIn("if (usedDataUrlFallback", html)


class TestSelfSignedHttpsAndDualBridge(unittest.TestCase):
    def test_self_signed_cert_generation_reuse_and_ip_san_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cert_dir = Path(tmp)
            cert_path, key_path = ensure_self_signed_cert(cert_dir, extra_ips=["192.168.10.25"])
            self.assertTrue(cert_path.is_file())
            self.assertTrue(key_path.is_file())

            cert1 = x509.load_pem_x509_certificate(cert_path.read_bytes())
            san1 = cert1.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            ips1 = set(san1.get_values_for_type(x509.IPAddress))
            dns1 = set(san1.get_values_for_type(x509.DNSName))
            self.assertIn("localhost", dns1)
            self.assertIn(ipaddress.ip_address("127.0.0.1"), ips1)
            self.assertIn(ipaddress.ip_address("192.168.10.25"), ips1)

            # Same IP set -> reuses existing cert without regenerating
            ensure_self_signed_cert(cert_dir, extra_ips=["192.168.10.25"])
            cert2 = x509.load_pem_x509_certificate(cert_path.read_bytes())
            self.assertEqual(cert1.serial_number, cert2.serial_number)

            # New LAN IP added -> automatically regenerates cert containing new IP SAN
            ensure_self_signed_cert(cert_dir, extra_ips=["192.168.10.25", "10.0.0.42"])
            cert3 = x509.load_pem_x509_certificate(cert_path.read_bytes())
            self.assertNotEqual(cert1.serial_number, cert3.serial_number)
            san3 = cert3.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            ips3 = set(san3.get_values_for_type(x509.IPAddress))
            self.assertIn(ipaddress.ip_address("10.0.0.42"), ips3)

    def test_dual_http_and_https_share_frame_buffer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cert_path, key_path = ensure_self_signed_cert(Path(tmp), extra_ips=["127.0.0.1"])
            shared_buf = camera_bridge.LatestFrameBuffer()
            https_srv = camera_bridge.create_bridge_server(
                host="127.0.0.1",
                port=0,
                cert_path=cert_path,
                key_path=key_path,
                frame_buffer=shared_buf,
            )
            https_port = https_srv.server_address[1]
            http_srv = camera_bridge.create_bridge_server(
                host="127.0.0.1",
                port=0,
                frame_buffer=shared_buf,
                https_port=https_port,
            )
            http_port = http_srv.server_address[1]

            t_http = threading.Thread(target=http_srv.serve_forever, daemon=True)
            t_https = threading.Thread(target=https_srv.serve_forever, daemon=True)
            t_http.start()
            t_https.start()
            try:
                # HTTP root page advertises the auto-HTTPS port
                with urllib.request.urlopen(f"http://127.0.0.1:{http_port}/") as resp:
                    html = resp.read().decode("utf-8")
                    self.assertIn(f'data-https-port="{https_port}"', html)

                # Upload JPEG over HTTPS (as phone browser does)
                img = np.full((180, 320, 3), (30, 60, 230), dtype=np.uint8)
                jpeg = camera_sender.encode_frame_jpeg(img, max_width=320, quality=90)
                ctx = ssl._create_unverified_context()
                conn = http.client.HTTPSConnection("127.0.0.1", https_port, timeout=3.0, context=ctx)
                try:
                    conn.request("POST", "/frame", body=jpeg, headers={"Content-Type": "image/jpeg"})
                    post_resp = conn.getresponse()
                    post_resp.read()
                    self.assertEqual(post_resp.status, 204)
                finally:
                    conn.close()

                # Local PC reads the exact frame via HTTP (play_no_camera.bat compatibility)
                stream = open_camera(f"http://127.0.0.1:{http_port}", width=640, height=360)
                self.assertIsNotNone(stream)
                assert isinstance(stream, NetworkCameraStream)
                try:
                    alive, frame, seq = stream.get_latest()
                    self.assertTrue(alive)
                    self.assertTrue(stream.has_real_frame)
                    self.assertGreaterEqual(seq, 1)
                    b, g, r = (int(v) for v in frame[90, 160])
                    self.assertGreater(r, 200)
                    self.assertLess(b, 80)
                finally:
                    stream.close()
            finally:
                http_srv.shutdown()
                http_srv.server_close()
                https_srv.shutdown()
                https_srv.server_close()
                t_http.join(timeout=2.0)
                t_https.join(timeout=2.0)


class TestTunnelTokenAuthAndHelpers(unittest.TestCase):
    def setUp(self) -> None:
        self.token = "test-session-token-9876"
        self.server = camera_bridge.create_bridge_server(
            host="127.0.0.1",
            port=0,
            access_token=self.token,
        )
        self.port = self.server.server_address[1]
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join(timeout=2.0)

    def test_direct_local_access_allowed_without_token(self) -> None:
        # Local PC (play_no_camera.bat) hits http://127.0.0.1 without proxy headers -> allowed
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health") as resp:
            self.assertEqual(resp.status, 200)
            info = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(info["token_protected"])

    def test_proxied_tunnel_requests_require_valid_token(self) -> None:
        img = np.full((120, 160, 3), (40, 200, 40), dtype=np.uint8)
        jpeg = camera_sender.encode_frame_jpeg(img, max_width=160, quality=85)

        # 1) Tunneled GET / without token -> 403
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3.0)
        try:
            conn.request(
                "GET",
                "/",
                headers={
                    "Host": "demo.trycloudflare.com",
                    "CF-Connecting-IP": "203.0.113.10",
                },
            )
            r1 = conn.getresponse()
            r1.read()
            self.assertEqual(r1.status, 403)

            # 2) Tunneled GET / with wrong token -> 403
            conn.request(
                "GET",
                "/?token=wrong-token",
                headers={
                    "Host": "demo.trycloudflare.com",
                    "CF-Connecting-IP": "203.0.113.10",
                },
            )
            r2 = conn.getresponse()
            r2.read()
            self.assertEqual(r2.status, 403)

            # 3) Tunneled GET / with valid ?token=... -> 200
            conn.request(
                "GET",
                f"/?token={self.token}",
                headers={
                    "Host": "demo.trycloudflare.com",
                    "CF-Connecting-IP": "203.0.113.10",
                },
            )
            r3 = conn.getresponse()
            body3 = r3.read().decode("utf-8")
            self.assertEqual(r3.status, 200)
            self.assertIn("Untitled26Dec CAMERA", body3)

            # 4) Tunneled POST /frame without token -> 403
            conn.request(
                "POST",
                "/frame",
                body=jpeg,
                headers={
                    "Host": "demo.trycloudflare.com",
                    "X-Forwarded-For": "203.0.113.10",
                    "Content-Type": "image/jpeg",
                },
            )
            r4 = conn.getresponse()
            r4.read()
            self.assertEqual(r4.status, 403)

            # 5) Tunneled POST /frame with X-Bridge-Token -> 204
            conn.request(
                "POST",
                "/frame",
                body=jpeg,
                headers={
                    "Host": "demo.trycloudflare.com",
                    "CF-Connecting-IP": "203.0.113.10",
                    "X-Bridge-Token": self.token,
                    "Content-Type": "image/jpeg",
                },
            )
            r5 = conn.getresponse()
            r5.read()
            self.assertEqual(r5.status, 204)
        finally:
            conn.close()

    def test_trycloudflare_url_extraction_and_cli_flags(self) -> None:
        import sys
        from unittest import mock

        sample_log = "2026-12-10T00:40:00Z INF |  https://happy-slalom-demo.trycloudflare.com  |"
        self.assertEqual(
            camera_bridge.extract_trycloudflare_url(sample_log),
            "https://happy-slalom-demo.trycloudflare.com",
        )
        self.assertIsNone(camera_bridge.extract_trycloudflare_url("INF Starting tunnel..."))
        self.assertEqual(
            camera_bridge._append_token_query("https://demo.trycloudflare.com", "abc123"),
            "https://demo.trycloudflare.com/?token=abc123",
        )
        self.assertEqual(
            camera_bridge.extract_localhost_run_url("87f62caa7283d7.app.lhr.life tunneled with tls termination, https://87f62caa7283d7.app.lhr.life"),
            "https://87f62caa7283d7.app.lhr.life",
        )
        self.assertEqual(
            camera_bridge.extract_localhost_run_url(
                json.dumps({"type": "run.localhost.tunnel.registered", "data": {"address": "87f62caa7283d7.app.lhr.life"}})
            ),
            "https://87f62caa7283d7.app.lhr.life",
        )
        self.assertIsNone(camera_bridge.extract_localhost_run_url("https://admin.localhost.run/docs"))

        with mock.patch.object(
            sys,
            "argv",
            ["camera_bridge.py", "--tunnel", "--tunnel-provider", "localhost.run", "--https-port", "9443", "--no-qr"],
        ):
            args = camera_bridge.parse_args()
            self.assertTrue(args.tunnel)
            self.assertEqual(args.tunnel_provider, "localhost.run")
            self.assertEqual(args.https_port, 9443)
            self.assertTrue(args.no_qr)

    def test_terminal_qr_renderer_utf8_and_cp932_fallback(self) -> None:
        url = "https://happy-slalom-demo.trycloudflare.com/?token=abc123"
        qr_utf8 = render_terminal_qr(url, encoding="utf-8")
        self.assertTrue(any(ch in qr_utf8 for ch in ("█", "▀", "▄")))
        self.assertGreater(len(qr_utf8.splitlines()), 10)

        qr_cp932 = render_terminal_qr(url, encoding="cp932")
        # Must encode cleanly to Shift-JIS/cp932 without UnicodeEncodeError
        qr_cp932.encode("cp932")
        self.assertIn("##", qr_cp932)

    def test_client_log_endpoint_auth_and_pc_logging(self) -> None:
        self.server.verbose_logs = True
        captured: list[tuple[str, str]] = []
        with mock.patch.object(camera_bridge, "log_event", side_effect=lambda cat, msg: captured.append((cat, msg))):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3.0)
            try:
                body = json.dumps(
                    {"level": "info", "event": "page_loaded", "detail": "secure=true mediaDevices=true"}
                ).encode("utf-8")
                # Unauthorized proxied request -> 403
                conn.request(
                    "POST",
                    "/client-log",
                    body=body,
                    headers={
                        "Host": "demo.trycloudflare.com",
                        "CF-Connecting-IP": "203.0.113.42",
                        "Content-Type": "application/json",
                        "User-Agent": "Mozilla/5.0 (Linux; Android 14) DuckDuckGo/5",
                    },
                )
                r1 = conn.getresponse()
                r1.read()
                self.assertEqual(r1.status, 403)

                # Authorized proxied request -> 204 and logged to PC terminal with DuckDuckGo/Android label
                conn.request(
                    "POST",
                    "/client-log",
                    body=body,
                    headers={
                        "Host": "demo.trycloudflare.com",
                        "CF-Connecting-IP": "203.0.113.42",
                        "X-Bridge-Token": self.token,
                        "Content-Type": "application/json",
                        "User-Agent": "Mozilla/5.0 (Linux; Android 14) DuckDuckGo/5",
                    },
                )
                r2 = conn.getresponse()
                r2.read()
                self.assertEqual(r2.status, 204)
            finally:
                conn.close()

        self.assertTrue(any(cat == "AUTH-DENIED" for cat, _ in captured))
        self.assertTrue(
            any(cat == "PHONE" and "page_loaded" in msg and "DuckDuckGo/Android" in msg for cat, msg in captured)
        )

    def test_summarize_user_agent_browsers(self) -> None:
        self.assertEqual(
            camera_bridge.summarize_user_agent("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 DuckDuckGo/5"),
            "DuckDuckGo/Android",
        )
        self.assertEqual(
            camera_bridge.summarize_user_agent("Mozilla/5.0 (Android 14; Mobile; rv:132.0) Gecko/132.0 Firefox/132.0"),
            "Firefox/Android",
        )
        self.assertEqual(
            camera_bridge.summarize_user_agent("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1"),
            "Safari/iOS",
        )

    def test_non_blocking_tls_recovers_after_bad_handshake(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cert_path, key_path = ensure_self_signed_cert(Path(tmp), extra_ips=["127.0.0.1"])
            https_srv = camera_bridge.create_bridge_server(
                host="127.0.0.1",
                port=0,
                cert_path=cert_path,
                key_path=key_path,
                verbose_logs=True,
            )
            https_port = https_srv.server_address[1]
            t_https = threading.Thread(target=https_srv.serve_forever, daemon=True)
            t_https.start()
            captured: list[tuple[str, str]] = []
            try:
                with mock.patch.object(
                    camera_bridge, "log_event", side_effect=lambda cat, msg: captured.append((cat, msg))
                ):
                    # Send plain HTTP bytes to HTTPS port -> triggers SSLError in worker thread
                    with socket.create_connection(("127.0.0.1", https_port), timeout=2.0) as raw_sock:
                        raw_sock.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
                        try:
                            raw_sock.recv(64)
                        except OSError:
                            pass

                    # Subsequent valid HTTPS connection must succeed immediately without hanging
                    ctx = ssl._create_unverified_context()
                    conn = http.client.HTTPSConnection("127.0.0.1", https_port, timeout=3.0, context=ctx)
                    try:
                        conn.request("GET", "/health")
                        resp = conn.getresponse()
                        body = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual(resp.status, 200)
                        self.assertEqual(body["status"], "ok")
                    finally:
                        conn.close()
            finally:
                https_srv.shutdown()
                https_srv.server_close()
                t_https.join(timeout=2.0)

            self.assertTrue(any(cat == "TLS-ERROR" for cat, _ in captured))

    def test_out_of_order_pipelined_client_seq_frames_are_ignored(self) -> None:
        buf = camera_bridge.LatestFrameBuffer()
        seq1 = buf.update(b"frame-10", client_session="sessA", client_seq=10)
        self.assertEqual(seq1, 1)
        # Older out-of-order frame from same session must be ignored
        seq_stale = buf.update(b"frame-08", client_session="sessA", client_seq=8)
        self.assertEqual(seq_stale, 1)
        self.assertEqual(buf.get_latest()[0], b"frame-10")

        # Newer frame from same session updates normally
        seq2 = buf.update(b"frame-11", client_session="sessA", client_seq=11)
        self.assertEqual(seq2, 2)
        self.assertEqual(buf.get_latest()[0], b"frame-11")

        # New session with lower seq resets tracking and updates normally
        seq3 = buf.update(b"frame-new-1", client_session="sessB", client_seq=1)
        self.assertEqual(seq3, 3)
        self.assertEqual(buf.get_latest()[0], b"frame-new-1")

    def test_control_endpoint_auto_launches_and_stops_game_and_suppresses_trailing_frame(self) -> None:
        class _FakeProc:
            def __init__(self, cmd: list[str]) -> None:
                self.cmd = cmd
                self.pid = 4242
                self._alive = True

            def poll(self) -> int | None:
                return None if self._alive else 0

            def terminate(self) -> None:
                self._alive = False

            def kill(self) -> None:
                self._alive = False

            def wait(self, timeout: float | None = None) -> int:
                del timeout
                self._alive = False
                return 0

        spawned: list[_FakeProc] = []

        def fake_spawn(cmd: list[str]) -> _FakeProc:
            proc = _FakeProc(cmd)
            spawned.append(proc)
            return proc

        controller = camera_bridge.GameProcessController(
            f"http://127.0.0.1:{self.port}",
            verbose_logs=False,
            spawn_fn=fake_spawn,
        )
        self.server.game_controller = controller

        img = np.full((120, 160, 3), (40, 200, 40), dtype=np.uint8)
        jpeg = camera_sender.encode_frame_jpeg(img, max_width=160, quality=80)

        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3.0)
        try:
            # 1) Unauthorized proxied /control -> 403
            conn.request(
                "POST",
                "/control",
                body=json.dumps({"action": "start"}).encode("utf-8"),
                headers={
                    "Host": "demo.trycloudflare.com",
                    "CF-Connecting-IP": "203.0.113.10",
                    "Content-Type": "application/json",
                },
            )
            r0 = conn.getresponse()
            r0.read()
            self.assertEqual(r0.status, 403)
            self.assertEqual(len(spawned), 0)

            # 2) Authorized start -> launches game once
            conn.request(
                "POST",
                "/control",
                body=json.dumps({"action": "start"}).encode("utf-8"),
                headers={
                    "Host": "demo.trycloudflare.com",
                    "CF-Connecting-IP": "203.0.113.10",
                    "X-Bridge-Token": self.token,
                    "Content-Type": "application/json",
                },
            )
            r1 = conn.getresponse()
            info1 = json.loads(r1.read().decode("utf-8"))
            self.assertEqual(r1.status, 200)
            self.assertTrue(info1["game_running"])
            self.assertEqual(len(spawned), 1)
            self.assertIn("--network-cam", spawned[0].cmd)

            # 3) Authorized stop -> stops game
            conn.request(
                "POST",
                "/control",
                body=json.dumps({"action": "stop"}).encode("utf-8"),
                headers={
                    "Host": "demo.trycloudflare.com",
                    "CF-Connecting-IP": "203.0.113.10",
                    "X-Bridge-Token": self.token,
                    "Content-Type": "application/json",
                },
            )
            r2 = conn.getresponse()
            info2 = json.loads(r2.read().decode("utf-8"))
            self.assertEqual(r2.status, 200)
            self.assertFalse(info2["game_running"])
            self.assertFalse(controller.is_running)

            # 4) Trailing in-flight POST /frame immediately after stop must NOT relaunch the game
            conn.request(
                "POST",
                "/frame",
                body=jpeg,
                headers={
                    "Host": "demo.trycloudflare.com",
                    "CF-Connecting-IP": "203.0.113.10",
                    "X-Bridge-Token": self.token,
                    "Content-Type": "image/jpeg",
                },
            )
            r3 = conn.getresponse()
            r3.read()
            self.assertEqual(r3.status, 204)
            self.assertFalse(controller.is_running)
            self.assertEqual(len(spawned), 1)
        finally:
            conn.close()

    def test_public_icon_paths_return_204_without_token(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3.0)
        try:
            for icon_path in ("/favicon.ico", "/apple-touch-icon.png"):
                conn.request(
                    "GET",
                    icon_path,
                    headers={
                        "Host": "demo.trycloudflare.com",
                        "CF-Connecting-IP": "203.0.113.10",
                    },
                )
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 204, icon_path)
        finally:
            conn.close()

    def test_websocket_binary_frame_streaming_ping_pong_and_auth(self) -> None:
        # 1) Unmask helper preserves leading zero bytes and arbitrary lengths
        mask = b"\x37\xfa\x21\x3d"
        raw = b"\x00\x01\x02hello-jpeg-bytes!"
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(raw))
        self.assertEqual(camera_bridge._unmask_ws_payload(masked, mask), raw)

        def build_client_ws_frame(opcode: int, payload: bytes) -> bytes:
            mkey = b"\x12\x34\x56\x78"
            hdr = bytearray([0x80 | (opcode & 0x0F)])
            n = len(payload)
            if n < 126:
                hdr.append(0x80 | n)
            elif n < 65536:
                hdr.append(0x80 | 126)
                hdr.extend(struct.pack("!H", n))
            else:
                hdr.append(0x80 | 127)
                hdr.extend(struct.pack("!Q", n))
            hdr.extend(mkey)
            masked_body = bytes(b ^ mkey[i % 4] for i, b in enumerate(payload))
            return bytes(hdr) + masked_body

        ws_key = base64.b64encode(b"0123456789abcdef").decode("ascii")
        expected_accept = base64.b64encode(
            hashlib.sha1((ws_key + camera_bridge._WS_GUID).encode("ascii")).digest()
        ).decode("ascii")

        # 2) Proxied WebSocket without token -> 403 Forbidden
        with socket.create_connection(("127.0.0.1", self.port), timeout=3.0) as s_denied:
            req = (
                "GET /ws HTTP/1.1\r\n"
                "Host: demo.trycloudflare.com\r\n"
                "CF-Connecting-IP: 203.0.113.10\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {ws_key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            ).encode("ascii")
            s_denied.sendall(req)
            resp_head = s_denied.recv(512).decode("ascii", errors="replace")
            self.assertIn("403", resp_head)

        # 3) Authorized WebSocket -> 101 Switching Protocols, Ping->Pong, Binary JPEG frame stored
        img = np.full((120, 160, 3), (220, 40, 20), dtype=np.uint8)
        jpeg = camera_sender.encode_frame_jpeg(img, max_width=160, quality=85)
        with socket.create_connection(("127.0.0.1", self.port), timeout=3.0) as s_ws:
            req = (
                f"GET /ws?token={self.token} HTTP/1.1\r\n"
                "Host: demo.trycloudflare.com\r\n"
                "CF-Connecting-IP: 203.0.113.10\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {ws_key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            ).encode("ascii")
            s_ws.sendall(req)
            handshake = s_ws.recv(1024).decode("ascii", errors="replace")
            self.assertIn("101 Switching Protocols", handshake)
            self.assertIn(expected_accept, handshake)

            # Ping -> expects Pong
            s_ws.sendall(build_client_ws_frame(0x9, b"hi"))
            pong = s_ws.recv(16)
            self.assertEqual(pong, b"\x8a\x02hi")

            # Send binary JPEG frame and close cleanly
            s_ws.sendall(build_client_ws_frame(0x2, jpeg))
            s_ws.sendall(build_client_ws_frame(0x8, b""))

        deadline = time.perf_counter() + 2.0
        while time.perf_counter() < deadline:
            latest, _, _ = self.server.frame_buffer.get_latest()
            if latest == jpeg:
                break
            time.sleep(0.02)
        self.assertEqual(self.server.frame_buffer.get_latest()[0], jpeg)


if __name__ == "__main__":
    unittest.main()
