"""カメラブリッジの HTTP リクエストルーティング・JPEG 受信/配信ハンドラ。"""

from __future__ import annotations

import json
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from typing import Any

from untitled26dec.infrastructure.bridge.bridge_auth import (
    _PROXY_HEADERS, describe_client, is_authorized_request, is_direct_local_request,
)
from untitled26dec.infrastructure.bridge.bridge_log import emit_log
from untitled26dec.infrastructure.bridge.bridge_server import CameraBridgeHTTPServer
from untitled26dec.infrastructure.bridge.latest_frame_buffer import LatestFrameBuffer
from untitled26dec.infrastructure.bridge.mjpeg_responder import serve_mjpeg_stream
from untitled26dec.infrastructure.bridge.ws_protocol import serve_websocket_stream
from untitled26dec.infrastructure.camera_bridge_html import render_mobile_sender_html

_PUBLIC_ICON_PATHS = ("/favicon.ico", "/apple-touch-icon.png", "/apple-touch-icon-precomposed.png")


class CameraBridgeHandler(BaseHTTPRequestHandler):
    """モバイル送信画面 (/)・クライアント診断ログ (POST /client-log)・JPEG 受信/配信を処理する。"""

    protocol_version = "HTTP/1.1"
    MAX_FRAME_BYTES = 5 * 1024 * 1024
    MAX_CLIENT_LOG_BYTES = 16 * 1024

    def log_message(self, format: str, *args: Any) -> None: del format, args

    @property
    def _bridge_server(self) -> CameraBridgeHTTPServer:
        assert isinstance(self.server, CameraBridgeHTTPServer)
        return self.server

    @property
    def _buffer(self) -> LatestFrameBuffer: return self._bridge_server.frame_buffer

    def _emit_log(self, category: str, message: str) -> None:
        if self._bridge_server.verbose_logs: emit_log(category, message)

    def _client_descriptor(self) -> str: return describe_client(self)

    def _is_direct_local_request(self) -> bool: return is_direct_local_request(self)

    def _is_authorized(self) -> bool: return is_authorized_request(self)

    def _drain_request_body(self) -> None:
        """Windows TCP RST 防止のため小容量の未読リクエストボディを安全に排出する。"""
        try: raw_len = int(self.headers.get("Content-Length", "0"))
        except ValueError: raw_len = 0
        if 0 < raw_len <= self.MAX_FRAME_BYTES:
            try: self.rfile.read(raw_len)
            except OSError: pass

    def _send_forbidden(self) -> None:
        """認証トークン不一致時に 403 Forbidden を返し接続を閉じる。"""
        clean_path = self.path.split("?", 1)[0]
        self._emit_log("AUTH-DENIED", f"403 {self.command} {clean_path} from {self._client_descriptor()} (missing or invalid token)")
        self._drain_request_body()
        self.close_connection = True
        msg = "Forbidden: valid session token is required. Open the full URL or QR code shown on the PC terminal.\n"
        self._send_bytes(HTTPStatus.FORBIDDEN, "text/plain; charset=utf-8", msg.encode("utf-8"), {"Connection": "close"})

    def _send_bytes(self, status: HTTPStatus, content_type: str, body: bytes, extra_headers: dict[str, str] | None = None) -> None:
        """共通ヘッダ付きの固定長 HTTP レスポンスを送信する。"""
        self.send_response(status)
        if content_type: self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for key, val in extra_headers.items(): self.send_header(key, val)
        self.end_headers()
        if body: self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any] | None:
        try: length = int(self.headers.get("Content-Length", "0"))
        except ValueError: length = 0
        if length <= 0 or length > self.MAX_CLIENT_LOG_BYTES:
            self.close_connection = True
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"", {"Connection": "close"})
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"")
            return None

    def _serve_mobile_page(self) -> None:
        self._emit_log("CONNECT", f"GET {self.path.split('?', 1)[0]} -> 200 OK from {self._client_descriptor()}")
        html = render_mobile_sender_html(self._bridge_server.https_port, bool(self._bridge_server.access_token))
        self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf-8"))

    def _serve_health(self) -> None:
        jpeg, seq, updated_at = self._buffer.get_latest()
        age = round(max(0.0, time.time() - updated_at), 3) if updated_at > 0 else None
        info = {"status": "ok", "has_frame": jpeg is not None, "seq": seq, "last_frame_age_sec": age, "https_port": self._bridge_server.https_port, "token_protected": bool(self._bridge_server.access_token)}
        self._send_bytes(HTTPStatus.OK, "application/json", json.dumps(info).encode("utf-8"))

    def _serve_latest_frame(self) -> None:
        jpeg, seq, _ = self._buffer.get_latest()
        if jpeg is None:
            self._send_bytes(HTTPStatus.NO_CONTENT, "", b"", {"X-Frame-Seq": "0"})
            return
        self._send_bytes(HTTPStatus.OK, "image/jpeg", jpeg, {"X-Frame-Seq": str(seq)})

    def _handle_client_log(self) -> None:
        payload = self._read_json_body()
        if payload is None: return
        level = str(payload.get("level", "info")).upper()[:8]
        event = str(payload.get("event", "log"))[:48]
        detail = str(payload.get("detail", ""))[:320]
        self._emit_log("PHONE", f"[{level}] {event}: {detail} ({self._client_descriptor()})")
        self._send_bytes(HTTPStatus.NO_CONTENT, "", b"")

    def _handle_control(self) -> None:
        payload = self._read_json_body()
        if payload is None: return
        action = str(payload.get("action", "")).strip().lower()
        if action not in ("start", "stop"):
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"")
            return
        controller = self._bridge_server.game_controller
        self._emit_log("CONTROL", f"action={action} from {self._client_descriptor()}")
        if controller is not None:
            if action == "start": controller.start(trigger=f"phone:{action}")
            else: controller.stop(trigger=f"phone:{action}")
        resp_obj = {"status": "ok", "action": action, "auto_play": controller is not None, "game_running": controller.is_running if controller is not None else False}
        self._send_bytes(HTTPStatus.OK, "application/json", json.dumps(resp_obj).encode("utf-8"))

    def _on_ws_binary(self, data: bytes) -> None:
        desc = self._client_descriptor()
        self._buffer.update(data)
        self._bridge_server.stats_tracker.record_frame(f"{desc} [WS]", len(data))
        if self._bridge_server.game_controller is not None: self._bridge_server.game_controller.start(trigger="first_frame", from_frame=True)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in _PUBLIC_ICON_PATHS:
            self._send_bytes(HTTPStatus.NO_CONTENT, "", b"")
            return
        if not self._is_authorized():
            self._send_forbidden()
            return
        if path in ("/", "/index.html"): self._serve_mobile_page()
        elif path == "/ws": serve_websocket_stream(self, self._on_ws_binary, self.MAX_FRAME_BYTES)
        elif path == "/health": self._serve_health()
        elif path in ("/frame", "/frame.jpg"): self._serve_latest_frame()
        elif path == "/stream.mjpg": serve_mjpeg_stream(self)
        else: self._send_bytes(HTTPStatus.NOT_FOUND, "", b"")

    def do_POST(self) -> None:
        if not self._is_authorized():
            self._send_forbidden()
            return
        path = self.path.split("?", 1)[0]
        if path == "/client-log":
            self._handle_client_log()
            return
        if path == "/control":
            self._handle_control()
            return
        if path != "/frame":
            self._drain_request_body()
            self.close_connection = True
            self._send_bytes(HTTPStatus.NOT_FOUND, "", b"", {"Connection": "close"})
            return
        try: length = int(self.headers.get("Content-Length", "0"))
        except ValueError: length = 0
        if length <= 0 or length > self.MAX_FRAME_BYTES:
            self.close_connection = True
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"", {"Connection": "close"})
            return
        data = self.rfile.read(length)
        raw_seq = (self.headers.get("X-Client-Seq") or "").strip()
        try: client_seq = int(raw_seq) if raw_seq else None
        except ValueError: client_seq = None
        client_session = (self.headers.get("X-Client-Session") or "").strip()
        seq = self._buffer.update(data, client_session=client_session, client_seq=client_seq)
        self._bridge_server.stats_tracker.record_frame(self._client_descriptor(), len(data))
        if self._bridge_server.game_controller is not None: self._bridge_server.game_controller.start(trigger="first_frame", from_frame=True)
        self._send_bytes(HTTPStatus.NO_CONTENT, "", b"", {"X-Frame-Seq": str(seq)})


__all__ = ["_PROXY_HEADERS", "_PUBLIC_ICON_PATHS", "CameraBridgeHandler"]
