"""Tests for tunnel token auth, URL extraction, CLI flags, QR rendering, and client-log endpoint."""

from __future__ import annotations

import http.client
import json
import sys
import threading
import unittest
import urllib.request
from unittest import mock

import numpy as np

import camera_bridge
import camera_sender
from untitled26dec.infrastructure.terminal_qr import render_terminal_qr


class TestBridgeAuthAndLogs(unittest.TestCase):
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

    def test_direct_local_access_allowed_without_token(self) -> None:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health") as resp:
            self.assertEqual(resp.status, 200)
            self.assertTrue(json.loads(resp.read().decode("utf-8"))["token_protected"])

    def test_proxied_tunnel_requests_require_valid_token(self) -> None:
        img = np.full((120, 160, 3), (40, 200, 40), dtype=np.uint8)
        jpeg = camera_sender.encode_frame_jpeg(img, 160, 85)
        proxy_hdr = {"Host": "demo.trycloudflare.com", "CF-Connecting-IP": "203.0.113.10"}

        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3.0)
        try:
            conn.request("GET", "/", headers=proxy_hdr)
            r1 = conn.getresponse()
            r1.read()
            self.assertEqual(r1.status, 403)

            conn.request("GET", "/?token=wrong-token", headers=proxy_hdr)
            r2 = conn.getresponse()
            r2.read()
            self.assertEqual(r2.status, 403)

            conn.request("GET", f"/?token={self.token}", headers=proxy_hdr)
            r3 = conn.getresponse()
            self.assertEqual(r3.status, 200)
            self.assertIn("Untitled26Dec CAMERA", r3.read().decode("utf-8"))

            hdr_no_tok = {"Host": "demo.trycloudflare.com", "X-Forwarded-For": "203.0.113.10", "Content-Type": "image/jpeg"}
            conn.request("POST", "/frame", body=jpeg, headers=hdr_no_tok)
            r4 = conn.getresponse()
            r4.read()
            self.assertEqual(r4.status, 403)

            hdr_tok = {**proxy_hdr, "X-Bridge-Token": self.token, "Content-Type": "image/jpeg"}
            conn.request("POST", "/frame", body=jpeg, headers=hdr_tok)
            r5 = conn.getresponse()
            r5.read()
            self.assertEqual(r5.status, 204)
        finally:
            conn.close()

    def test_trycloudflare_url_extraction_and_cli_flags(self) -> None:
        sample_log = "2026-12-10T00:40:00Z INF |  https://happy-slalom-demo.trycloudflare.com  |"
        self.assertEqual(camera_bridge.extract_trycloudflare_url(sample_log), "https://happy-slalom-demo.trycloudflare.com")
        self.assertIsNone(camera_bridge.extract_trycloudflare_url("INF Starting tunnel..."))
        self.assertEqual(camera_bridge._append_token_query("https://demo.trycloudflare.com", "abc123"), "https://demo.trycloudflare.com/?token=abc123")
        lhr_txt = "87f62caa7283d7.app.lhr.life tunneled with tls termination, https://87f62caa7283d7.app.lhr.life"
        self.assertEqual(camera_bridge.extract_localhost_run_url(lhr_txt), "https://87f62caa7283d7.app.lhr.life")
        lhr_json = json.dumps({"type": "run.localhost.tunnel.registered", "data": {"address": "87f62caa7283d7.app.lhr.life"}})
        self.assertEqual(camera_bridge.extract_localhost_run_url(lhr_json), "https://87f62caa7283d7.app.lhr.life")
        self.assertIsNone(camera_bridge.extract_localhost_run_url("https://admin.localhost.run/docs"))

        argv = ["camera_bridge.py", "--tunnel", "--tunnel-provider", "localhost.run", "--https-port", "9443", "--no-qr"]
        with mock.patch.object(sys, "argv", argv):
            args = camera_bridge.parse_args()
            self.assertEqual((args.tunnel, args.tunnel_provider, args.https_port, args.no_qr), (True, "localhost.run", 9443, True))

    def test_terminal_qr_renderer_utf8_and_cp932_fallback(self) -> None:
        url = "https://happy-slalom-demo.trycloudflare.com/?token=abc123"
        qr_utf8 = render_terminal_qr(url, encoding="utf-8")
        self.assertTrue(any(ch in qr_utf8 for ch in ("█", "▀", "▄")) and len(qr_utf8.splitlines()) > 10)
        qr_cp932 = render_terminal_qr(url, encoding="cp932")
        qr_cp932.encode("cp932")
        self.assertIn("##", qr_cp932)

    def test_client_log_endpoint_auth_and_pc_logging(self) -> None:
        self.server.verbose_logs = True
        captured: list[tuple[str, str]] = []
        body = json.dumps({"level": "info", "event": "page_loaded", "detail": "secure=true mediaDevices=true"}).encode("utf-8")
        base_hdr = {"Host": "demo.trycloudflare.com", "CF-Connecting-IP": "203.0.113.42", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0 (Linux; Android 14) DuckDuckGo/5"}
        with mock.patch.object(camera_bridge, "log_event", side_effect=lambda cat, msg: captured.append((cat, msg))):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3.0)
            try:
                conn.request("POST", "/client-log", body=body, headers=base_hdr)
                r1 = conn.getresponse()
                r1.read()
                self.assertEqual(r1.status, 403)
                conn.request("POST", "/client-log", body=body, headers={**base_hdr, "X-Bridge-Token": self.token})
                r2 = conn.getresponse()
                r2.read()
                self.assertEqual(r2.status, 204)
            finally:
                conn.close()
        self.assertTrue(any(cat == "AUTH-DENIED" for cat, _ in captured))
        self.assertTrue(any(cat == "PHONE" and "page_loaded" in msg and "DuckDuckGo/Android" in msg for cat, msg in captured))

    def test_summarize_user_agent_browsers(self) -> None:
        self.assertEqual(camera_bridge.summarize_user_agent("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 DuckDuckGo/5"), "DuckDuckGo/Android")
        self.assertEqual(camera_bridge.summarize_user_agent("Mozilla/5.0 (Android 14; Mobile; rv:132.0) Gecko/132.0 Firefox/132.0"), "Firefox/Android")
        self.assertEqual(camera_bridge.summarize_user_agent("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1"), "Safari/iOS")

    def test_public_icon_paths_return_204_without_token(self) -> None:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3.0)
        hdrs = {"Host": "demo.trycloudflare.com", "CF-Connecting-IP": "203.0.113.10"}
        try:
            for icon_path in ("/favicon.ico", "/apple-touch-icon.png"):
                conn.request("GET", icon_path, headers=hdrs)
                resp = conn.getresponse()
                resp.read()
                self.assertEqual(resp.status, 204, icon_path)
        finally:
            conn.close()


if __name__ == "__main__": unittest.main()
