"""Tests for auto self-signed TLS certs, dual HTTP+HTTPS bridge, and non-blocking TLS recovery."""

from __future__ import annotations

import http.client
import ipaddress
import json
import socket
import ssl
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

import numpy as np
from cryptography import x509

import camera_bridge
import camera_sender
from untitled26dec.infrastructure.hand_tracker import NetworkCameraStream, open_camera
from untitled26dec.infrastructure.tls_certs import ensure_self_signed_cert


class TestSelfSignedHttpsAndDualBridge(unittest.TestCase):
    def test_self_signed_cert_generation_reuse_and_ip_san_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cert_dir = Path(tmp)
            cert_path, key_path = ensure_self_signed_cert(cert_dir, extra_ips=["192.168.10.25"])
            self.assertTrue(cert_path.is_file() and key_path.is_file())

            cert1 = x509.load_pem_x509_certificate(cert_path.read_bytes())
            san1 = cert1.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            ips1 = set(san1.get_values_for_type(x509.IPAddress))
            dns1 = set(san1.get_values_for_type(x509.DNSName))
            self.assertIn("localhost", dns1)
            self.assertIn(ipaddress.ip_address("127.0.0.1"), ips1)
            self.assertIn(ipaddress.ip_address("192.168.10.25"), ips1)

            ensure_self_signed_cert(cert_dir, extra_ips=["192.168.10.25"])
            cert2 = x509.load_pem_x509_certificate(cert_path.read_bytes())
            self.assertEqual(cert1.serial_number, cert2.serial_number)

            ensure_self_signed_cert(cert_dir, extra_ips=["192.168.10.25", "10.0.0.42"])
            cert3 = x509.load_pem_x509_certificate(cert_path.read_bytes())
            self.assertNotEqual(cert1.serial_number, cert3.serial_number)
            san3 = cert3.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            self.assertIn(ipaddress.ip_address("10.0.0.42"), set(san3.get_values_for_type(x509.IPAddress)))

    def test_dual_http_and_https_share_frame_buffer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cert_path, key_path = ensure_self_signed_cert(Path(tmp), extra_ips=["127.0.0.1"])
            shared_buf = camera_bridge.LatestFrameBuffer()
            https_srv = camera_bridge.create_bridge_server("127.0.0.1", 0, cert_path, key_path, frame_buffer=shared_buf)
            https_port = https_srv.server_address[1]
            http_srv = camera_bridge.create_bridge_server("127.0.0.1", 0, frame_buffer=shared_buf, https_port=https_port)
            http_port = http_srv.server_address[1]

            t_http = threading.Thread(target=http_srv.serve_forever, daemon=True)
            t_https = threading.Thread(target=https_srv.serve_forever, daemon=True)
            t_http.start()
            t_https.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{http_port}/") as resp:
                    self.assertIn(f'data-https-port="{https_port}"', resp.read().decode("utf-8"))

                img = np.full((180, 320, 3), (30, 60, 230), dtype=np.uint8)
                jpeg = camera_sender.encode_frame_jpeg(img, 320, 90)
                conn = http.client.HTTPSConnection("127.0.0.1", https_port, timeout=3.0, context=ssl._create_unverified_context())
                try:
                    conn.request("POST", "/frame", body=jpeg, headers={"Content-Type": "image/jpeg"})
                    post_resp = conn.getresponse()
                    post_resp.read()
                    self.assertEqual(post_resp.status, 204)
                finally:
                    conn.close()

                stream = open_camera(f"http://127.0.0.1:{http_port}", 640, 360)
                self.assertIsNotNone(stream)
                assert isinstance(stream, NetworkCameraStream)
                try:
                    alive, frame, seq = stream.get_latest()
                    self.assertTrue(alive and stream.has_real_frame and seq >= 1)
                    b, _, r = (int(v) for v in frame[90, 160])
                    self.assertTrue(r > 200 and b < 80)
                finally:
                    stream.close()
            finally:
                http_srv.shutdown()
                http_srv.server_close()
                https_srv.shutdown()
                https_srv.server_close()
                t_http.join(timeout=2.0)
                t_https.join(timeout=2.0)

    def test_non_blocking_tls_recovers_after_bad_handshake(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cert_path, key_path = ensure_self_signed_cert(Path(tmp), extra_ips=["127.0.0.1"])
            https_srv = camera_bridge.create_bridge_server("127.0.0.1", 0, cert_path, key_path, verbose_logs=True)
            https_port = https_srv.server_address[1]
            t_https = threading.Thread(target=https_srv.serve_forever, daemon=True)
            t_https.start()
            captured: list[tuple[str, str]] = []
            try:
                with mock.patch.object(camera_bridge, "log_event", side_effect=lambda cat, msg: captured.append((cat, msg))):
                    with socket.create_connection(("127.0.0.1", https_port), timeout=2.0) as raw_sock:
                        raw_sock.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
                        try: raw_sock.recv(64)
                        except OSError: pass

                    conn = http.client.HTTPSConnection("127.0.0.1", https_port, timeout=3.0, context=ssl._create_unverified_context())
                    try:
                        conn.request("GET", "/health")
                        resp = conn.getresponse()
                        body = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual((resp.status, body["status"]), (200, "ok"))
                    finally:
                        conn.close()
            finally:
                https_srv.shutdown()
                https_srv.server_close()
                t_https.join(timeout=2.0)
            self.assertTrue(any(cat == "TLS-ERROR" for cat, _ in captured))


if __name__ == "__main__": unittest.main()
