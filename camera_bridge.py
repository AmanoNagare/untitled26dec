"""スマホブラウザや別 PC から映像を受信・中継するローカル HTTP/HTTPS・MJPEG カメラブリッジサーバー。"""

from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import json
import re
import secrets
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from untitled26dec.infrastructure.camera_bridge_html import render_mobile_sender_html
from untitled26dec.infrastructure.terminal_qr import render_terminal_qr
from untitled26dec.infrastructure.tls_certs import ensure_self_signed_cert

_TRYCLOUDFLARE_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)
_LOCALHOSTRUN_RE = re.compile(r"https://[a-z0-9.-]+\.(?:lhr\.life|lhr\.rocks)", re.IGNORECASE)
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_PUBLIC_ICON_PATHS = ("/favicon.ico", "/apple-touch-icon.png", "/apple-touch-icon-precomposed.png")
_PROXY_HEADERS = (
    "CF-Connecting-IP",
    "CF-Ray",
    "X-Forwarded-For",
    "X-Forwarded-Host",
    "Forwarded",
)
_LOG_LOCK = threading.Lock()


def log_event(category: str, message: str) -> None:
    """タイムスタンプ付きでブリッジの接続・診断ログを標準出力へ即時出力する。"""
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    with _LOG_LOCK:
        print(f"[{ts}] [{category}] {message}", flush=True)


def summarize_user_agent(ua: str) -> str:
    """User-Agent 文字列から主要ブラウザ種別と OS を簡潔に要約する。"""
    if not ua:
        return "unknown"
    lower = ua.lower()
    if "duckduckgo" in lower or "ddg/" in lower:
        browser = "DuckDuckGo"
    elif "firefox" in lower or "fxios" in lower:
        browser = "Firefox"
    elif "edg" in lower:
        browser = "Edge"
    elif "opr/" in lower or "opera" in lower:
        browser = "Opera"
    elif "crios" in lower or "chrome" in lower:
        browser = "Chrome"
    elif "safari" in lower:
        browser = "Safari"
    else:
        browser = ua[:36]

    if "android" in lower:
        os_name = "Android"
    elif "iphone" in lower or "ipad" in lower or "ios" in lower:
        os_name = "iOS"
    elif "windows" in lower:
        os_name = "Windows"
    elif "mac os" in lower or "macintosh" in lower:
        os_name = "macOS"
    elif "linux" in lower:
        os_name = "Linux"
    else:
        os_name = ""

    return f"{browser}/{os_name}" if os_name else browser


def _unmask_ws_payload(data: bytes, mask: bytes) -> bytes:
    """RFC 6455 クライアントフレームの 4 バイトマスクを C 速度で高速解除する。"""
    if not data:
        return b""
    n = len(data)
    repeated = (mask * ((n // 4) + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(repeated, "big")).to_bytes(n, "big")


def _read_exact(stream: Any, length: int) -> bytes | None:
    """ストリームから厳密に length バイトを読み取る（EOF 時は None）。"""
    if length == 0:
        return b""
    chunks: list[bytes] = []
    remaining = length
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _encode_ws_frame(opcode: int, payload: bytes = b"") -> bytes:
    """サーバー→クライアント向け（マスクなし）RFC 6455 WebSocket フレームを生成する。"""
    header = bytearray([0x80 | (opcode & 0x0F)])
    n = len(payload)
    if n < 126:
        header.append(n)
    elif n < 65536:
        header.append(126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", n))
    return bytes(header) + payload


class LatestFrameBuffer:
    """最新 JPEG フレーム1枚のみを保持するスレッドセーフなバッファ（遅延滞留・逆順反映ゼロ）。"""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._jpeg: bytes | None = None
        self._seq: int = 0
        self._updated_at: float = 0.0
        self._last_client_session: str = ""
        self._last_client_seq: int = 0

    def update(
        self,
        jpeg_bytes: bytes,
        *,
        client_session: str = "",
        client_seq: int | None = None,
    ) -> int:
        """最新フレームを上書き保存し、待機中クライアントへ即時通知する。

        並列パイプライン送信で古いフレームが後から届いた場合は破棄して逆戻りを防ぐ。

        Args:
            jpeg_bytes: 送信側から受け取った JPEG 圧縮済みバイト列。
            client_session: 送信元セッション識別子（任意）。
            client_seq: 送信元が採番した単調増加シーケンス番号（任意）。
        """
        with self._cond:
            if client_seq is not None:
                if client_session == self._last_client_session and client_seq <= self._last_client_seq:
                    return self._seq
                self._last_client_session = client_session
                self._last_client_seq = client_seq
            self._jpeg = jpeg_bytes
            self._seq += 1
            self._updated_at = time.time()
            self._cond.notify_all()
            return self._seq

    def get_latest(self) -> tuple[bytes | None, int, float]:
        """最新の (JPEG バイト列, シーケンス番号, 更新時刻) を返す。"""
        with self._cond:
            return self._jpeg, self._seq, self._updated_at

    def wait_for_next(self, last_seq: int, timeout: float = 1.0) -> tuple[bytes | None, int]:
        """指定シーケンス番号より新しいフレームが届くまで最大 timeout 秒待機する。

        Args:
            last_seq: クライアントが直前に配信完了したフレームのシーケンス番号。
            timeout: 新規フレーム未着時に待機を打ち切る最大秒数。
        """
        with self._cond:
            if self._seq == last_seq:
                self._cond.wait(timeout=timeout)
            return self._jpeg, self._seq


class StreamStatsTracker:
    """受信フレームの初回到着・定期 FPS ログをまとめて出力するための状態管理。"""

    def __init__(self, log_interval_sec: float = 5.0, enabled: bool = True) -> None:
        self._lock = threading.Lock()
        self._log_interval_sec = log_interval_sec
        self._enabled = enabled
        self._total_frames = 0
        self._window_frames = 0
        self._window_start = 0.0
        self._last_sender = ""

    def record_frame(self, sender_label: str, byte_len: int) -> None:
        """フレーム受信を記録し、初回および一定間隔ごとにサマリーログを出力する。"""
        now = time.monotonic()
        msg: str | None = None
        with self._lock:
            self._total_frames += 1
            self._window_frames += 1
            kb = byte_len / 1024.0
            if self._total_frames == 1 or sender_label != self._last_sender:
                self._last_sender = sender_label
                self._window_start = now
                self._window_frames = 0
                msg = (
                    f"First frame received from {sender_label} "
                    f"({kb:.1f} KB, seq={self._total_frames})"
                )
            else:
                elapsed = now - self._window_start
                if elapsed >= self._log_interval_sec:
                    fps = self._window_frames / max(elapsed, 1e-3)
                    msg = (
                        f"Receiving {fps:.1f} FPS from {sender_label} "
                        f"(total={self._total_frames}, last={kb:.1f} KB)"
                    )
                    self._window_start = now
                    self._window_frames = 0
        if msg and self._enabled:
            log_event("STREAM", msg)


class GameProcessController:
    """カメラ開始／停止やキーボード [P]/[S] に連動して Untitled26Dec 本体を自動起動・終了する管理クラス。"""

    def __init__(
        self,
        local_url: str,
        *,
        project_dir: Path | None = None,
        verbose_logs: bool = True,
        spawn_fn: Callable[[list[str]], Any] | None = None,
    ) -> None:
        self._local_url = local_url
        self._project_dir = project_dir if project_dir is not None else Path(__file__).resolve().parent
        self._verbose_logs = verbose_logs
        self._spawn_fn = spawn_fn
        self._lock = threading.Lock()
        self._proc: Any = None
        self._suppress_frame_autostart_until: float = 0.0

    @property
    def is_running(self) -> bool:
        """ゲーム本体プロセスが現在稼働中なら True を返す。"""
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    def _build_command(self) -> list[str]:
        """Untitled26Dec 本体をネットワークカメラモードで起動するコマンド列を返す。"""
        main_script = self._project_dir / "main.py"
        return [
            sys.executable,
            str(main_script),
            "--network-cam",
            "--network-url",
            self._local_url,
        ]

    def start(self, trigger: str = "manual", *, from_frame: bool = False) -> bool:
        """ゲーム本体が未起動であれば自動起動する。"""
        with self._lock:
            if from_frame and time.monotonic() < self._suppress_frame_autostart_until:
                return False
            if self._proc is not None and self._proc.poll() is None:
                return False
            cmd = self._build_command()
            if self._spawn_fn is not None:
                self._proc = self._spawn_fn(cmd)
            else:
                self._proc = subprocess.Popen(cmd, cwd=str(self._project_dir))
            pid = getattr(self._proc, "pid", None)
        if self._verbose_logs:
            log_event("AUTOPLAY", f"Launched Untitled26Dec (trigger={trigger}, pid={pid})")
        return True

    def stop(self, trigger: str = "manual") -> bool:
        """稼働中のゲーム本体プロセスを安全に終了する。"""
        with self._lock:
            # 停止直後に遅延到着した残りフレームで誤って再起動しないよう短い猶予を設ける
            self._suppress_frame_autostart_until = time.monotonic() + 2.5
            proc = self._proc
            self._proc = None
        if proc is None or proc.poll() is not None:
            return False
        try:
            proc.terminate()
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2.0)
        except OSError:
            pass
        if self._verbose_logs:
            log_event("AUTOPLAY", f"Stopped Untitled26Dec (trigger={trigger})")
        return True


class CameraBridgeHTTPServer(ThreadingHTTPServer):
    """共有の LatestFrameBuffer・認証トークン・非ブロッキング TLS・自動起動制御を保持するサーバー。"""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_cls: type[BaseHTTPRequestHandler],
        *,
        frame_buffer: LatestFrameBuffer | None = None,
        access_token: str | None = None,
        https_port: int | None = None,
        ssl_context: ssl.SSLContext | None = None,
        scheme_label: str = "HTTP",
        verbose_logs: bool = True,
        stats_tracker: StreamStatsTracker | None = None,
        game_controller: GameProcessController | None = None,
    ) -> None:
        self.frame_buffer = frame_buffer if frame_buffer is not None else LatestFrameBuffer()
        self.access_token = access_token or None
        self.https_port = https_port
        self.ssl_context = ssl_context
        self.scheme_label = scheme_label
        self.verbose_logs = verbose_logs
        self.stats_tracker = (
            stats_tracker if stats_tracker is not None else StreamStatsTracker(enabled=verbose_logs)
        )
        self.game_controller = game_controller
        super().__init__(server_address, handler_cls)

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        """ワーカースレッド内で TLS ハンドシェイクを実行し、accept スレッドの詰まりを防ぐ。"""
        conn = request
        if self.ssl_context is not None:
            try:
                conn.settimeout(10.0)
                conn = self.ssl_context.wrap_socket(conn, server_side=True)
                conn.settimeout(None)
            except ssl.SSLError as exc:
                if self.verbose_logs:
                    ip = client_address[0] if client_address else "unknown"
                    log_event(
                        "TLS-ERROR",
                        f"Handshake failed from {ip}: {exc} "
                        "(ブラウザが自己署名証明書を拒否/中断した可能性があります → DuckDuckGo/Firefox は no_camera_tunnel.bat を推奨)",
                    )
                self.shutdown_request(request)
                return
            except OSError as exc:
                if self.verbose_logs:
                    ip = client_address[0] if client_address else "unknown"
                    log_event("TLS-ERROR", f"Socket closed during TLS handshake from {ip}: {exc}")
                self.shutdown_request(request)
                return

        super().process_request_thread(conn, client_address)


class CameraBridgeHandler(BaseHTTPRequestHandler):
    """モバイル送信画面 (/)・クライアント診断ログ (POST /client-log)・JPEG 受信/配信を処理する。"""

    protocol_version = "HTTP/1.1"
    MAX_FRAME_BYTES = 5 * 1024 * 1024
    MAX_CLIENT_LOG_BYTES = 16 * 1024

    def log_message(self, format: str, *args: Any) -> None:
        """標準の毎フレームアクセスログは抑制し、構造化ログへ一本化する。"""
        del format, args

    @property
    def _bridge_server(self) -> CameraBridgeHTTPServer:
        assert isinstance(self.server, CameraBridgeHTTPServer)
        return self.server

    @property
    def _buffer(self) -> LatestFrameBuffer:
        return self._bridge_server.frame_buffer

    def _emit_log(self, category: str, message: str) -> None:
        """サーバーのログ出力設定が有効な場合のみターミナルへログを表示する。"""
        if self._bridge_server.verbose_logs:
            log_event(category, message)

    def _client_descriptor(self) -> str:
        """接続元 IP・経路（Tunnel / HTTPS / HTTP）・ブラウザ要約を整形して返す。"""
        cf_ip = (self.headers.get("CF-Connecting-IP") or "").strip()
        xff = (self.headers.get("X-Forwarded-For") or "").strip()
        if cf_ip:
            via = "Tunnel"
            peer = cf_ip
        elif xff:
            via = "Proxy"
            peer = xff.split(",", 1)[0].strip()
        else:
            via = self._bridge_server.scheme_label
            peer = str(self.client_address[0]) if self.client_address else "unknown"

        ua_short = summarize_user_agent(self.headers.get("User-Agent") or "")
        return f"{peer} via {via} ({ua_short})"

    def _is_direct_local_request(self) -> bool:
        """トンネルやプロキシを経由しないローカル PC からの直接アクセスか判定する。"""
        client_ip = str(self.client_address[0]) if self.client_address else ""
        if client_ip not in ("127.0.0.1", "::1"):
            return False
        for hdr in _PROXY_HEADERS:
            if self.headers.get(hdr):
                return False
        host_header = (self.headers.get("Host") or "").strip().lower()
        if not host_header:
            return True
        if host_header.startswith("[::1]"):
            return True
        host_only = host_header.split(":", 1)[0]
        return host_only in ("localhost", "127.0.0.1")

    def _is_authorized(self) -> bool:
        """認証トークンが設定されている場合にアクセス可否を検証する。"""
        expected = self._bridge_server.access_token
        if not expected:
            return True
        if self._is_direct_local_request():
            return True

        provided = (self.headers.get("X-Bridge-Token") or "").strip()
        if not provided:
            parsed = urllib.parse.urlsplit(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            values = qs.get("token")
            if values:
                provided = values[0].strip()

        if not provided:
            return False
        return secrets.compare_digest(provided, expected)

    def _send_forbidden(self) -> None:
        """認証トークン不一致時に 403 Forbidden を返し、Keep-Alive 境界崩れを防ぐため接続を閉じる。"""
        self._emit_log(
            "AUTH-DENIED",
            f"403 {self.command} {self.path.split('?', 1)[0]} from {self._client_descriptor()} "
            "(missing or invalid token)",
        )
        self.close_connection = True
        body = (
            "Forbidden: valid session token is required. "
            "Open the full URL or QR code shown on the PC terminal.\n"
        ).encode("utf-8")
        self._send_bytes(
            HTTPStatus.FORBIDDEN,
            "text/plain; charset=utf-8",
            body,
            {"Connection": "close"},
        )

    def _send_bytes(
        self,
        status: HTTPStatus,
        content_type: str,
        body: bytes,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        """共通ヘッダ付きの固定長 HTTP レスポンスを送信する。"""
        self.send_response(status)
        if content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for key, val in extra_headers.items():
                self.send_header(key, val)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _serve_mobile_page(self) -> None:
        """スマホブラウザ用のカメラ送信 UI ページを返し、接続ログを記録する。"""
        self._emit_log("CONNECT", f"GET {self.path.split('?', 1)[0]} -> 200 OK from {self._client_descriptor()}")
        html = render_mobile_sender_html(
            https_port=self._bridge_server.https_port,
            require_token=bool(self._bridge_server.access_token),
        )
        self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf-8"))

    def _serve_health(self) -> None:
        """サーバー稼働状態と最新フレーム鮮度を JSON で返す。"""
        jpeg, seq, updated_at = self._buffer.get_latest()
        age = round(max(0.0, time.time() - updated_at), 3) if updated_at > 0 else None
        payload = json.dumps(
            {
                "status": "ok",
                "has_frame": jpeg is not None,
                "seq": seq,
                "last_frame_age_sec": age,
                "https_port": self._bridge_server.https_port,
                "token_protected": bool(self._bridge_server.access_token),
            }
        ).encode("utf-8")
        self._send_bytes(HTTPStatus.OK, "application/json", payload)

    def _serve_latest_frame(self) -> None:
        """最新の単発 JPEG フレームを返す（未受信時は 204 No Content）。"""
        jpeg, seq, _ = self._buffer.get_latest()
        if jpeg is None:
            self._send_bytes(HTTPStatus.NO_CONTENT, "", b"", {"X-Frame-Seq": "0"})
            return
        self._send_bytes(HTTPStatus.OK, "image/jpeg", jpeg, {"X-Frame-Seq": str(seq)})

    def _serve_mjpeg_stream(self) -> None:
        """最新フレーム更新のたびに multipart/x-mixed-replace で MJPEG 配信する。"""
        desc = self._client_descriptor()
        self._emit_log("GAME", f"MJPEG viewer connected: {desc}")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=untitled26decframe")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Connection", "close")
        self.end_headers()
        last_seq = 0
        try:
            while True:
                jpeg, seq = self._buffer.wait_for_next(last_seq, timeout=0.5)
                if jpeg is None or seq == last_seq:
                    continue
                last_seq = seq
                header = (
                    b"--untitled26decframe\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(jpeg)}\r\n".encode("ascii")
                    + f"X-Frame-Seq: {seq}\r\n\r\n".encode("ascii")
                )
                self.wfile.write(header)
                self.wfile.write(jpeg)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            self._emit_log("GAME", f"MJPEG viewer disconnected: {desc}")
            return

    def _handle_client_log(self) -> None:
        """スマホブラウザから送信された診断ログ (POST /client-log) を PC ターミナルへ表示する。"""
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0

        if length <= 0 or length > self.MAX_CLIENT_LOG_BYTES:
            self.close_connection = True
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"", {"Connection": "close"})
            return

        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"")
            return

        level = str(payload.get("level", "info")).upper()[:8]
        event = str(payload.get("event", "log"))[:48]
        detail = str(payload.get("detail", ""))[:320]
        self._emit_log(
            "PHONE",
            f"[{level}] {event}: {detail} ({self._client_descriptor()})",
        )
        self._send_bytes(HTTPStatus.NO_CONTENT, "", b"")

    def _handle_control(self) -> None:
        """スマホ側 Start / Stop ボタンからの制御信号 (POST /control) でゲーム本体を連動制御する。"""
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0

        if length <= 0 or length > self.MAX_CLIENT_LOG_BYTES:
            self.close_connection = True
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"", {"Connection": "close"})
            return

        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"")
            return

        action = str(payload.get("action", "")).strip().lower()
        controller = self._bridge_server.game_controller
        if action not in ("start", "stop"):
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"")
            return

        self._emit_log("CONTROL", f"action={action} from {self._client_descriptor()}")
        if controller is not None:
            if action == "start":
                controller.start(trigger=f"phone:{action}")
            else:
                controller.stop(trigger=f"phone:{action}")

        resp_body = json.dumps(
            {
                "status": "ok",
                "action": action,
                "auto_play": controller is not None,
                "game_running": controller.is_running if controller is not None else False,
            }
        ).encode("utf-8")
        self._send_bytes(HTTPStatus.OK, "application/json", resp_body)

    def _serve_websocket_stream(self) -> None:
        """RFC 6455 バイナリ WebSocket (/ws) でスマホから低遅延 JPEG フレームを連続受信する。"""
        ws_key = (self.headers.get("Sec-WebSocket-Key") or "").strip()
        upgrade = (self.headers.get("Upgrade") or "").strip().lower()
        if not ws_key or upgrade != "websocket":
            self._send_bytes(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", b"WebSocket upgrade required.\n")
            return

        accept = base64.b64encode(hashlib.sha1((ws_key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
        resp = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
        ).encode("ascii")
        self.wfile.write(resp)
        self.wfile.flush()
        self.close_connection = True

        desc = self._client_descriptor()
        self._emit_log("WS", f"WebSocket camera stream connected: {desc}")
        fragments: list[bytes] = []
        frag_opcode = 0
        try:
            while True:
                hdr = _read_exact(self.rfile, 2)
                if hdr is None:
                    break
                b1, b2 = hdr[0], hdr[1]
                fin = bool(b1 & 0x80)
                opcode = b1 & 0x0F
                masked = bool(b2 & 0x80)
                length = b2 & 0x7F

                if length == 126:
                    ext = _read_exact(self.rfile, 2)
                    if ext is None:
                        break
                    length = struct.unpack("!H", ext)[0]
                elif length == 127:
                    ext = _read_exact(self.rfile, 8)
                    if ext is None:
                        break
                    length = struct.unpack("!Q", ext)[0]

                if length > self.MAX_FRAME_BYTES:
                    self.wfile.write(_encode_ws_frame(0x8))
                    self.wfile.flush()
                    break

                mask_key = _read_exact(self.rfile, 4) if masked else b""
                if masked and mask_key is None:
                    break

                payload = _read_exact(self.rfile, length)
                if payload is None:
                    break
                if masked and mask_key:
                    payload = _unmask_ws_payload(payload, mask_key)

                if opcode == 0x8:  # Close
                    try:
                        self.wfile.write(_encode_ws_frame(0x8))
                        self.wfile.flush()
                    except OSError:
                        pass
                    break
                if opcode == 0x9:  # Ping -> Pong
                    self.wfile.write(_encode_ws_frame(0xA, payload[:125]))
                    self.wfile.flush()
                    continue
                if opcode == 0xA:  # Pong
                    continue

                if opcode in (0x1, 0x2):
                    if fin:
                        message_opcode = opcode
                        message_bytes = payload
                    else:
                        frag_opcode = opcode
                        fragments = [payload]
                        continue
                elif opcode == 0x0:  # Continuation
                    fragments.append(payload)
                    if not fin:
                        continue
                    message_opcode = frag_opcode
                    message_bytes = b"".join(fragments)
                    fragments.clear()
                else:
                    continue

                if message_opcode == 0x2 and message_bytes:
                    self._buffer.update(message_bytes)
                    self._bridge_server.stats_tracker.record_frame(f"{desc} [WS]", len(message_bytes))
                    if self._bridge_server.game_controller is not None:
                        self._bridge_server.game_controller.start(trigger="first_frame", from_frame=True)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            self._emit_log("WS", f"WebSocket camera stream disconnected: {desc}")

    def do_GET(self) -> None:
        """パスに応じてモバイル UI・WebSocket・ヘルスチェック・単発 JPEG・MJPEG へ振り分ける。"""
        path = self.path.split("?", 1)[0]
        if path in _PUBLIC_ICON_PATHS:
            self._send_bytes(HTTPStatus.NO_CONTENT, "", b"")
            return

        if not self._is_authorized():
            self._send_forbidden()
            return

        if path in ("/", "/index.html"):
            self._serve_mobile_page()
        elif path == "/ws":
            self._serve_websocket_stream()
        elif path == "/health":
            self._serve_health()
        elif path in ("/frame", "/frame.jpg"):
            self._serve_latest_frame()
        elif path == "/stream.mjpg":
            self._serve_mjpeg_stream()
        else:
            self._send_bytes(HTTPStatus.NOT_FOUND, "", b"")

    def do_POST(self) -> None:
        """POST /frame（JPEG フレーム）・POST /control（開始/停止）・POST /client-log を処理する。"""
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
            self.close_connection = True
            self._send_bytes(HTTPStatus.NOT_FOUND, "", b"", {"Connection": "close"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0

        if length <= 0 or length > self.MAX_FRAME_BYTES:
            self.close_connection = True
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"", {"Connection": "close"})
            return

        data = self.rfile.read(length)
        raw_client_seq = (self.headers.get("X-Client-Seq") or "").strip()
        try:
            client_seq = int(raw_client_seq) if raw_client_seq else None
        except ValueError:
            client_seq = None
        client_session = (self.headers.get("X-Client-Session") or "").strip()

        seq = self._buffer.update(data, client_session=client_session, client_seq=client_seq)
        self._bridge_server.stats_tracker.record_frame(self._client_descriptor(), len(data))
        if self._bridge_server.game_controller is not None:
            self._bridge_server.game_controller.start(trigger="first_frame", from_frame=True)
        self._send_bytes(HTTPStatus.NO_CONTENT, "", b"", {"X-Frame-Seq": str(seq)})


def detect_local_ips() -> list[str]:
    """スマホ接続案内用にローカル LAN の IPv4 アドレス候補を取得する。"""
    ips: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                ips.append(ip)
    except OSError:
        pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = str(info[4][0])
            if ip and not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


def extract_trycloudflare_url(text: str) -> str | None:
    """cloudflared の出力行から trycloudflare.com の公開 HTTPS URL を抽出する。"""
    match = _TRYCLOUDFLARE_RE.search(text)
    return match.group(0) if match else None


def extract_localhost_run_url(text: str) -> str | None:
    """localhost.run の JSON またはテキスト出力から公開 HTTPS URL を抽出する。"""
    stripped = text.strip()
    if stripped.startswith("{"):
        try:
            payload = json.loads(stripped)
            data = payload.get("data") if isinstance(payload, dict) else None
            if isinstance(data, dict):
                addr = str(data.get("address", "")).strip()
                if addr and "." in addr and "admin.localhost.run" not in addr:
                    return addr if addr.startswith("https://") else f"https://{addr}"
        except json.JSONDecodeError:
            pass
    match = _LOCALHOSTRUN_RE.search(stripped)
    return match.group(0) if match else None


def find_cloudflared_binary(
    explicit_path: Path | None = None,
    base_dir: Path | None = None,
) -> Path | None:
    """cloudflared 実行ファイルの場所を探索して返す（未検出時は None）。"""
    if explicit_path is not None:
        return explicit_path if explicit_path.is_file() else None

    root = base_dir if base_dir is not None else Path(__file__).resolve().parent
    local_candidates = (
        root / ".tools" / "cloudflared.exe",
        root / ".tools" / "cloudflared",
    )
    for candidate in local_candidates:
        if candidate.is_file():
            return candidate

    found = shutil.which("cloudflared")
    return Path(found) if found else None


class CloudflareQuickTunnel:
    """cloudflared Quick Tunnel 子プロセスを起動・監視・終了するラッパー。"""

    def __init__(self, binary_path: Path, verbose_logs: bool = True) -> None:
        self._binary_path = binary_path
        self._verbose_logs = verbose_logs
        self._proc: subprocess.Popen[str] | None = None
        self._reader_thread: threading.Thread | None = None
        self._url_ready = threading.Event()
        self._conn_registered = threading.Event()
        self._public_url: str | None = None
        self._recent_lines: list[str] = []

    @property
    def public_url(self) -> str | None:
        return self._public_url

    @staticmethod
    def _wait_for_dns_via_doh(hostname: str, timeout: float = 15.0) -> bool:
        """Cloudflare 1.1.1.1 DoH 経由で DNS 公開完了を確認する（ローカル/学内 DNS に NXDOMAIN をキャッシュさせない）。"""
        url = f"https://1.1.1.1/dns-query?name={urllib.parse.quote(hostname, safe='')}&type=A"
        req = urllib.request.Request(url, headers={"Accept": "application/dns-json"})
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(req, timeout=3.0) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if data.get("Status") == 0 and data.get("Answer"):
                    return True
            except Exception:
                pass
            time.sleep(0.75)
        return False

    def start(self, local_url: str, timeout: float = 25.0, max_attempts: int = 2) -> str:
        """Quick Tunnel を起動し、エッジ登録と 1.1.1.1 DoH での DNS 公開を確認したうえで公開 HTTPS URL を返す。"""
        cmd = [
            str(self._binary_path),
            "tunnel",
            "--url",
            local_url,
            "--no-autoupdate",
        ]
        last_tail = ""
        for attempt in range(1, max(1, max_attempts) + 1):
            self._url_ready.clear()
            self._conn_registered.clear()
            self._public_url = None
            self._recent_lines.clear()
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            self._reader_thread = threading.Thread(target=self._consume_output, daemon=True)
            self._reader_thread.start()

            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                if self._url_ready.wait(timeout=0.2):
                    assert self._public_url is not None
                    if self._verbose_logs:
                        log_event("TUNNEL", "Waiting for edge registration & Cloudflare DNS propagation (via 1.1.1.1 DoH)...")
                    self._conn_registered.wait(timeout=10.0)
                    host = urllib.parse.urlsplit(self._public_url).hostname or ""
                    if host:
                        resolved = self._wait_for_dns_via_doh(host, timeout=15.0)
                        if resolved:
                            # Give recursive carrier/campus resolvers a short buffer before the phone queries
                            time.sleep(2.0)
                            if self._verbose_logs:
                                log_event("TUNNEL", f"DNS published globally for {host} (safe to scan QR now)")
                        elif self._verbose_logs:
                            log_event(
                                "TUNNEL",
                                f"Could not verify DNS via 1.1.1.1 for {host}; wait ~5s before opening on phone.",
                            )
                    return self._public_url
                if self._proc.poll() is not None:
                    break

            self.stop()
            last_tail = "\n".join(self._recent_lines[-8:])
            is_rate_limited = "429" in last_tail or "tunnelstore" in last_tail.lower()
            if attempt < max_attempts and is_rate_limited:
                wait_sec = 3.0 * attempt
                if self._verbose_logs:
                    log_event(
                        "TUNNEL",
                        f"Quick Tunnel returned temporary 429 (attempt {attempt}/{max_attempts}); "
                        f"retrying in {wait_sec:.1f}s...",
                    )
                time.sleep(wait_sec)
                continue
            break

        raise RuntimeError(
            "Failed to start Cloudflare Quick Tunnel within timeout.\n"
            + (f"cloudflared output:\n{last_tail}" if last_tail else "Check network/proxy settings.")
        )

    def _consume_output(self) -> None:
        """cloudflared の出力を監視し、公開 URL の抽出と主要ステータス・エラーのログ出力を行う。"""
        assert self._proc is not None
        stream = self._proc.stdout
        if stream is None:
            return
        try:
            for line in stream:
                stripped = line.strip()
                if not stripped:
                    continue
                self._recent_lines.append(stripped)
                if len(self._recent_lines) > 40:
                    self._recent_lines.pop(0)
                if not self._url_ready.is_set():
                    url = extract_trycloudflare_url(stripped)
                    if url:
                        self._public_url = url
                        self._url_ready.set()
                lower = stripped.lower()
                if "registered tunnel connection" in lower:
                    self._conn_registered.set()
                if self._verbose_logs:
                    if any(
                        kw in lower
                        for kw in (
                            "registered tunnel connection",
                            "err ",
                            "error",
                            "failed",
                            "unregistered tunnel connection",
                        )
                    ):
                        log_event("TUNNEL", stripped)
        except OSError:
            return

    def stop(self) -> None:
        """起動中の cloudflared プロセスを安全に終了する。"""
        proc = self._proc
        if proc is None:
            return
        self._proc = None
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)


class LocalhostRunTunnel:
    """OS 標準の ssh コマンドで localhost.run (ワイルドカード DNS *.lhr.life) の無料 HTTPS トンネルを張るラッパー。"""

    def __init__(self, ssh_binary: Path, verbose_logs: bool = True) -> None:
        self._ssh_binary = ssh_binary
        self._verbose_logs = verbose_logs
        self._proc: subprocess.Popen[str] | None = None
        self._reader_thread: threading.Thread | None = None
        self._url_ready = threading.Event()
        self._public_url: str | None = None
        self._recent_lines: list[str] = []

    @property
    def public_url(self) -> str | None:
        return self._public_url

    def start(self, local_port: int, timeout: float = 15.0) -> str:
        """SSH リバーストンネルを起動し、発行された https://*.lhr.life URL を返す。"""
        null_file = "NUL" if sys.platform == "win32" else "/dev/null"
        cmd = [
            str(self._ssh_binary),
            "-o",
            "StrictHostKeyChecking=no",
            "-o",
            f"UserKnownHostsFile={null_file}",
            "-o",
            "ConnectTimeout=8",
            "-o",
            "ServerAliveInterval=30",
            "-o",
            "ServerAliveCountMax=3",
            "-T",
            "-R",
            f"80:127.0.0.1:{local_port}",
            "nokey@localhost.run",
            "--",
            "--output",
            "json",
        ]
        self._url_ready.clear()
        self._public_url = None
        self._recent_lines.clear()
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        self._reader_thread = threading.Thread(target=self._consume_output, daemon=True)
        self._reader_thread.start()

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._url_ready.wait(timeout=0.2):
                assert self._public_url is not None
                if self._verbose_logs:
                    log_event("TUNNEL", f"localhost.run ready (wildcard DNS, instant resolution): {self._public_url}")
                return self._public_url
            if self._proc.poll() is not None:
                break

        self.stop()
        tail = "\n".join(self._recent_lines[-8:])
        raise RuntimeError(
            "Failed to start localhost.run SSH tunnel.\n"
            + (f"ssh output:\n{tail}" if tail else "Outbound TCP port 22 may be blocked on this network.")
        )

    def _consume_output(self) -> None:
        assert self._proc is not None
        stream = self._proc.stdout
        if stream is None:
            return
        try:
            for line in stream:
                stripped = line.strip()
                if not stripped:
                    continue
                self._recent_lines.append(stripped)
                if len(self._recent_lines) > 40:
                    self._recent_lines.pop(0)
                if not self._url_ready.is_set():
                    url = extract_localhost_run_url(stripped)
                    if url:
                        self._public_url = url
                        self._url_ready.set()
        except OSError:
            return

    def stop(self) -> None:
        proc = self._proc
        if proc is None:
            return
        self._proc = None
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)


def create_bridge_server(
    host: str = "0.0.0.0",
    port: int = 8765,
    cert_path: Path | None = None,
    key_path: Path | None = None,
    *,
    frame_buffer: LatestFrameBuffer | None = None,
    access_token: str | None = None,
    https_port: int | None = None,
    verbose_logs: bool = False,
    stats_tracker: StreamStatsTracker | None = None,
    game_controller: GameProcessController | None = None,
) -> CameraBridgeHTTPServer:
    """カメラブリッジ HTTP（または非ブロッキング TLS 付き HTTPS）サーバーを生成する。

    Args:
        host: 待受ネットワークインターフェース（"0.0.0.0" で全 NIC 待受）。
        port: 待受 TCP ポート番号（0 指定時は OS が空きポートを自動割当）。
        cert_path: HTTPS 有効化時に指定する PEM 証明書ファイルパス。
        key_path: 証明書に対応する秘密鍵ファイルパス（省略可）。
        frame_buffer: 複数サーバー間で共有するフレームバッファ（省略時は新規作成）。
        access_token: 外部・トンネルアクセス時に要求する任意セッション認証トークン。
        https_port: HTTP ページから案内する対向 HTTPS ポート番号（任意）。
        verbose_logs: 接続・TLS・スマホ診断ログを標準出力へ出すか。
        stats_tracker: HTTP/HTTPS 間で共有するフレーム受信統計トラッカー（任意）。
        game_controller: Start/Stop に連動してゲーム本体を起動・終了するコントローラ（任意）。
    """
    ssl_ctx: ssl.SSLContext | None = None
    scheme_label = "HTTP"
    if cert_path is not None:
        ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path) if key_path else None)
        scheme_label = "HTTPS"

    return CameraBridgeHTTPServer(
        (host, port),
        CameraBridgeHandler,
        frame_buffer=frame_buffer,
        access_token=access_token,
        https_port=https_port,
        ssl_context=ssl_ctx,
        scheme_label=scheme_label,
        verbose_logs=verbose_logs,
        stats_tracker=stats_tracker,
        game_controller=game_controller,
    )


def _append_token_query(url: str, token: str | None) -> str:
    """トークンが設定されている場合に正規のパス区切り付きで ?token=... を付与する。"""
    if not token:
        return url
    parts = urllib.parse.urlsplit(url)
    path = parts.path or "/"
    q_prefix = f"{parts.query}&" if parts.query else ""
    new_query = f"{q_prefix}token={urllib.parse.quote(token, safe='')}"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, new_query, parts.fragment))


def parse_args() -> argparse.Namespace:
    """コマンドライン引数を解析する。"""
    parser = argparse.ArgumentParser(
        description=(
            "Untitled26Dec Camera Bridge Server "
            "(receives frames from phone browser or camera_sender.py)."
        )
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0).")
    parser.add_argument("--port", type=int, default=8765, help="Bind HTTP port (default: 8765).")
    parser.add_argument(
        "--https-port",
        type=int,
        default=8766,
        help="Auto self-signed HTTPS port for LAN browsers (default: 8766, 0 for ephemeral).",
    )
    parser.add_argument(
        "--no-https",
        action="store_true",
        help="Disable the automatic secondary self-signed HTTPS listener.",
    )
    parser.add_argument("--cert", type=Path, default=None, help="Optional TLS certificate PEM for HTTPS.")
    parser.add_argument("--key", type=Path, default=None, help="Optional TLS private key PEM for HTTPS.")
    parser.add_argument(
        "--cert-dir",
        type=Path,
        default=Path(__file__).resolve().parent / ".certs",
        help="Directory for auto-generated self-signed TLS certificates.",
    )
    parser.add_argument(
        "--tunnel",
        action="store_true",
        help="Start trusted HTTPS tunnel (works on Firefox / DuckDuckGo / Safari).",
    )
    parser.add_argument(
        "--tunnel-provider",
        choices=("auto", "cloudflare", "localhost.run"),
        default="auto",
        help="Tunnel provider: auto (Cloudflare with localhost.run fallback), cloudflare, or localhost.run.",
    )
    parser.add_argument(
        "--cloudflared",
        type=Path,
        default=None,
        help="Optional explicit path to cloudflared executable.",
    )
    parser.add_argument(
        "--token",
        type=str,
        default=None,
        help="Optional explicit access token for remote/tunnel requests.",
    )
    parser.add_argument(
        "--no-token",
        action="store_true",
        help="Disable automatic one-time token authentication even in --tunnel mode.",
    )
    parser.add_argument(
        "--no-qr",
        action="store_true",
        help="Disable terminal QR code display.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress live connection and phone diagnostic logs.",
    )
    parser.add_argument(
        "--auto-play",
        action="store_true",
        help="Auto-launch Untitled26Dec when Start Camera is tapped (and stop on Stop), plus [P]/[S]/[Q] keys.",
    )
    return parser.parse_args()


def _start_auto_https_server(
    host: str,
    requested_port: int,
    cert_dir: Path,
    local_ips: list[str],
    shared_buffer: LatestFrameBuffer,
    access_token: str | None,
    verbose_logs: bool,
    stats_tracker: StreamStatsTracker,
    game_controller: GameProcessController | None,
) -> tuple[CameraBridgeHTTPServer | None, threading.Thread | None]:
    """LAN ブラウザ向けに自己署名証明書付き HTTPS サーバーを副待受で起動する。"""
    try:
        cert_path, key_path = ensure_self_signed_cert(cert_dir, extra_ips=local_ips)
    except Exception as exc:
        print(f"[Warning] Auto self-signed HTTPS setup skipped: {exc}")
        return None, None

    https_server: CameraBridgeHTTPServer | None = None
    for port_candidate in (requested_port, 0):
        try:
            https_server = create_bridge_server(
                host=host,
                port=port_candidate,
                cert_path=cert_path,
                key_path=key_path,
                frame_buffer=shared_buffer,
                access_token=access_token,
                verbose_logs=verbose_logs,
                stats_tracker=stats_tracker,
                game_controller=game_controller,
            )
            break
        except OSError as exc:
            if port_candidate == 0:
                print(f"[Warning] Failed to bind auto HTTPS listener: {exc}")
                return None, None
            print(f"[Warning] HTTPS port {port_candidate} is busy; assigning an open port...")

    assert https_server is not None
    thread = threading.Thread(target=https_server.serve_forever, daemon=True)
    thread.start()
    return https_server, thread


def _start_terminal_hotkey_listener(
    game_controller: GameProcessController,
    on_quit: Callable[[], None],
    stop_event: threading.Event,
) -> threading.Thread | None:
    """Windows コンソール上で [P] 起動・[S] 停止・[Q] 終了キーを非同期監視する。"""
    if sys.platform != "win32" or not sys.stdin.isatty():
        return None

    def _loop() -> None:
        import msvcrt

        while not stop_event.is_set():
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                key = ch.lower()
                if key == "p":
                    if not game_controller.start(trigger="keyboard:P"):
                        log_event("AUTOPLAY", "Untitled26Dec is already running.")
                elif key == "s":
                    if not game_controller.stop(trigger="keyboard:S"):
                        log_event("AUTOPLAY", "Untitled26Dec is not currently running.")
                elif key == "q":
                    log_event("AUTOPLAY", "Quit requested via keyboard [Q].")
                    on_quit()
                    return
            stop_event.wait(0.08)

    thread = threading.Thread(target=_loop, daemon=True)
    thread.start()
    return thread


def main() -> int:
    """ブリッジサーバーを起動し、接続 URL・QR コード・リアルタイム接続ログを表示して待機する。"""
    args = parse_args()
    verbose_logs = not args.quiet
    local_ips = detect_local_ips()
    access_token: str | None = None
    if not args.no_token:
        if args.token:
            access_token = args.token.strip() or None
        elif args.tunnel:
            access_token = secrets.token_urlsafe(18)

    shared_buffer = LatestFrameBuffer()
    shared_stats = StreamStatsTracker(enabled=verbose_logs)
    https_server: CameraBridgeHTTPServer | None = None
    https_thread: threading.Thread | None = None
    tunnel: CloudflareQuickTunnel | LocalhostRunTunnel | None = None

    primary_scheme = "https" if args.cert else "http"
    primary_server = create_bridge_server(
        args.host,
        args.port,
        args.cert,
        args.key,
        frame_buffer=shared_buffer,
        access_token=access_token,
        verbose_logs=verbose_logs,
        stats_tracker=shared_stats,
    )
    actual_port = primary_server.server_address[1]

    local_game_url = f"{primary_scheme}://127.0.0.1:{actual_port}"
    manual_controller = GameProcessController(local_game_url, verbose_logs=verbose_logs)
    auto_controller = manual_controller if args.auto_play else None
    primary_server.game_controller = auto_controller

    if args.cert is None and not args.no_https:
        https_server, https_thread = _start_auto_https_server(
            host=args.host,
            requested_port=args.https_port,
            cert_dir=args.cert_dir,
            local_ips=local_ips,
            shared_buffer=shared_buffer,
            access_token=access_token,
            verbose_logs=verbose_logs,
            stats_tracker=shared_stats,
            game_controller=auto_controller,
        )
        if https_server is not None:
            actual_https_port = https_server.server_address[1]
            primary_server.https_port = actual_https_port
            https_server.https_port = actual_https_port

    tunnel_url: str | None = None
    if args.tunnel:
        if args.cert is not None:
            print("[Warning] --tunnel requires HTTP on the primary port; omit --cert when using --tunnel.")
        else:
            provider = args.tunnel_provider
            raw_tunnel_url: str | None = None
            last_tunnel_err: Exception | None = None

            if provider in ("auto", "localhost.run"):
                ssh_bin = shutil.which("ssh")
                if ssh_bin is not None:
                    print("Starting localhost.run SSH Tunnel (instant wildcard HTTPS *.lhr.life)...")
                    lhr_tunnel = LocalhostRunTunnel(Path(ssh_bin), verbose_logs=verbose_logs)
                    try:
                        raw_tunnel_url = lhr_tunnel.start(actual_port)
                        tunnel = lhr_tunnel
                    except Exception as exc:
                        last_tunnel_err = exc
                        if provider == "auto":
                            log_event(
                                "TUNNEL",
                                "localhost.run SSH tunnel unavailable; falling back to Cloudflare Quick Tunnel...",
                            )
                elif provider == "localhost.run":
                    last_tunnel_err = RuntimeError("OpenSSH 'ssh' executable was not found in PATH.")

            if raw_tunnel_url is None and provider in ("auto", "cloudflare"):
                binary = find_cloudflared_binary(args.cloudflared)
                if binary is not None:
                    print("Starting Cloudflare Quick Tunnel (trusted HTTPS for Firefox / DuckDuckGo / Safari)...")
                    cf_tunnel = CloudflareQuickTunnel(binary, verbose_logs=verbose_logs)
                    try:
                        raw_tunnel_url = cf_tunnel.start(f"http://127.0.0.1:{actual_port}")
                        tunnel = cf_tunnel
                    except Exception as exc:
                        last_tunnel_err = exc
                elif provider == "cloudflare":
                    print(
                        "[Error] cloudflared was not found.\n"
                        "  Run no_camera_tunnel.bat / .ps1 to auto-download it, or pass --cloudflared <path>."
                    )
                    primary_server.server_close()
                    if https_server is not None:
                        https_server.shutdown()
                        https_server.server_close()
                    return 1

            if raw_tunnel_url is None:
                print(f"[Error] {last_tunnel_err or 'Failed to start HTTPS tunnel.'}")
                primary_server.server_close()
                if https_server is not None:
                    https_server.shutdown()
                    https_server.server_close()
                return 1
            tunnel_url = _append_token_query(raw_tunnel_url, access_token)

    print("============================================================")
    print("  Untitled26Dec Camera Bridge Server")
    print("============================================================")
    print(f"  Local URL (PC)    : {primary_scheme}://localhost:{actual_port}")
    if tunnel_url:
        print("  ----------------------------------------------------------")
        print("  Trusted HTTPS Tunnel (Firefox / DuckDuckGo / Safari / Chrome):")
        print(f"    {tunnel_url}")
    if https_server is not None:
        https_port = https_server.server_address[1]
        print("  ----------------------------------------------------------")
        print("  LAN Auto-HTTPS (Chrome / PC Firefox / Safari — accept cert warning once):")
        for ip in local_ips:
            print(f"    {_append_token_query(f'https://{ip}:{https_port}', access_token)}")
    if local_ips:
        print("  LAN HTTP (Android USB adb reverse / fallback):")
        for ip in local_ips:
            print(f"    {_append_token_query(f'{primary_scheme}://{ip}:{actual_port}', access_token)}")

    qr_target: str | None = None
    qr_label = ""
    if tunnel_url:
        qr_target = tunnel_url
        qr_label = "Trusted HTTPS Tunnel (Firefox / DuckDuckGo / Safari / Chrome)"
    elif https_server is not None and local_ips:
        https_port = https_server.server_address[1]
        qr_target = _append_token_query(f"https://{local_ips[0]}:{https_port}", access_token)
        qr_label = "LAN Auto-HTTPS"
    elif local_ips:
        qr_target = _append_token_query(f"{primary_scheme}://{local_ips[0]}:{actual_port}", access_token)
        qr_label = "LAN HTTP"

    if qr_target and not args.no_qr:
        print("")
        print(f"  Scan QR Code [{qr_label}]:")
        for line in render_terminal_qr(qr_target).splitlines():
            print("    " + line)

    print("")
    print("  1) Open the URL / QR code above on your phone browser and tap 'Start Camera'.")
    if not tunnel_url:
        print("     * For Firefox (Android) / DuckDuckGo: use no_camera_tunnel.bat / .ps1 (or --tunnel)")
        print(f"       or Android USB: adb reverse tcp:{actual_port} tcp:{actual_port} -> http://localhost:{actual_port}")
    if args.auto_play:
        print("  2) Auto-Play ON: tapping 'Start Camera' launches Untitled26Dec; 'Stop' closes it.")
        print("     Keyboard shortcuts here: [P] Launch game  |  [S] Stop game  |  [Q] Quit all")
    else:
        print("  2) Press [P] here to launch Untitled26Dec (or run play_no_camera.bat).")
        print("     Keyboard shortcuts here: [P] Launch game  |  [S] Stop game  |  [Q] Quit all")
    print("  3) Live connection & phone diagnostic logs will appear below:")
    print("     (If NOTHING appears here when opening the URL on your phone,")
    print("      your phone could not reach this PC — check Windows Firewall / Wi-Fi / Tunnel.)")
    print("  Press [Q] or Ctrl+C to stop.")
    print("============================================================")

    hotkey_stop = threading.Event()
    _start_terminal_hotkey_listener(
        manual_controller,
        on_quit=lambda: threading.Thread(target=primary_server.shutdown, daemon=True).start(),
        stop_event=hotkey_stop,
    )

    try:
        primary_server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Untitled26Dec Camera Bridge Server...")
    finally:
        hotkey_stop.set()
        manual_controller.stop(trigger="bridge_shutdown")
        if tunnel is not None:
            tunnel.stop()
        primary_server.server_close()
        if https_server is not None:
            https_server.shutdown()
            https_server.server_close()
        if https_thread is not None:
            https_thread.join(timeout=2.0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
