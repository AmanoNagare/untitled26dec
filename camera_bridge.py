"""スマホブラウザや別 PC から映像を受信・中継するローカル HTTP/MJPEG カメラブリッジサーバー。"""

from __future__ import annotations

import argparse
import json
import socket
import ssl
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from untitled26dec.infrastructure.camera_bridge_html import MOBILE_SENDER_HTML


class LatestFrameBuffer:
    """最新 JPEG フレーム1枚のみを保持するスレッドセーフなバッファ（遅延滞留ゼロ）。"""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._jpeg: bytes | None = None
        self._seq: int = 0
        self._updated_at: float = 0.0

    def update(self, jpeg_bytes: bytes) -> int:
        """最新フレームを上書き保存し、待機中クライアントへ即時通知する。

        Args:
            jpeg_bytes: 送信側から受け取った JPEG 圧縮済みバイト列。
        """
        with self._cond:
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


class CameraBridgeHTTPServer(ThreadingHTTPServer):
    """共有の LatestFrameBuffer を保持するマルチスレッド HTTP サーバー。"""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self, server_address: tuple[str, int], handler_cls: type[BaseHTTPRequestHandler]
    ) -> None:
        self.frame_buffer = LatestFrameBuffer()
        super().__init__(server_address, handler_cls)


class CameraBridgeHandler(BaseHTTPRequestHandler):
    """モバイル送信画面 (/)・JPEG 受信 (POST /frame)・配信 (/frame, /stream.mjpg) を処理するハンドラ。"""

    protocol_version = "HTTP/1.1"
    MAX_FRAME_BYTES = 5 * 1024 * 1024

    def log_message(self, format: str, *args: Any) -> None:
        """毎フレーム発生するアクセスログを抑制する。"""
        del format, args

    @property
    def _buffer(self) -> LatestFrameBuffer:
        assert isinstance(self.server, CameraBridgeHTTPServer)
        return self.server.frame_buffer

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
        """スマホブラウザ用のカメラ送信 UI ページを返す。"""
        self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", MOBILE_SENDER_HTML.encode("utf-8"))

    def _serve_health(self) -> None:
        """サーバー稼働状態と最新フレーム鮮度を JSON で返す。"""
        jpeg, seq, updated_at = self._buffer.get_latest()
        age = round(max(0.0, time.time() - updated_at), 3) if updated_at > 0 else None
        payload = json.dumps(
            {"status": "ok", "has_frame": jpeg is not None, "seq": seq, "last_frame_age_sec": age}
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
            return

    def do_GET(self) -> None:
        """パスに応じてモバイル UI・ヘルスチェック・単発 JPEG・MJPEG ストリームへ振り分ける。"""
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._serve_mobile_page()
        elif path == "/health":
            self._serve_health()
        elif path in ("/frame", "/frame.jpg"):
            self._serve_latest_frame()
        elif path == "/stream.mjpg":
            self._serve_mjpeg_stream()
        else:
            self._send_bytes(HTTPStatus.NOT_FOUND, "", b"")

    def do_POST(self) -> None:
        """POST /frame で送られた JPEG バイト列を最新フレームバッファへ上書き格納する。"""
        path = self.path.split("?", 1)[0]
        if path != "/frame":
            self._send_bytes(HTTPStatus.NOT_FOUND, "", b"")
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0

        if length <= 0 or length > self.MAX_FRAME_BYTES:
            self._send_bytes(HTTPStatus.BAD_REQUEST, "", b"")
            return

        seq = self._buffer.update(self.rfile.read(length))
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


def create_bridge_server(
    host: str = "0.0.0.0",
    port: int = 8765,
    cert_path: Path | None = None,
    key_path: Path | None = None,
) -> CameraBridgeHTTPServer:
    """カメラブリッジ HTTP（または TLS 証明書付き HTTPS）サーバーを生成する。

    Args:
        host: 待受ネットワークインターフェース（"0.0.0.0" で全 NIC 待受）。
        port: 待受 TCP ポート番号（0 指定時は OS が空きポートを自動割当）。
        cert_path: HTTPS 有効化時に指定する PEM 証明書ファイルパス。
        key_path: 証明書に対応する秘密鍵ファイルパス（省略可）。
    """
    server = CameraBridgeHTTPServer((host, port), CameraBridgeHandler)
    if cert_path is not None:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path) if key_path else None)
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
    return server


def parse_args() -> argparse.Namespace:
    """コマンドライン引数を解析する。"""
    parser = argparse.ArgumentParser(
        description="Untitled26Dec Camera Bridge Server (receives frames from phone browser or camera_sender.py)."
    )
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0).")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765).")
    parser.add_argument("--cert", type=Path, default=None, help="Optional TLS certificate PEM for HTTPS.")
    parser.add_argument("--key", type=Path, default=None, help="Optional TLS private key PEM for HTTPS.")
    return parser.parse_args()


def main() -> int:
    """ブリッジサーバーを起動し、接続 URL を表示して待機する。"""
    args = parse_args()
    scheme = "https" if args.cert else "http"
    server = create_bridge_server(args.host, args.port, args.cert, args.key)
    actual_port = server.server_address[1]

    print("========================================")
    print("  Untitled26Dec Camera Bridge Server")
    print("========================================")
    print(f"  Local URL   : {scheme}://localhost:{actual_port}")
    for ip in detect_local_ips():
        print(f"  Network URL : {scheme}://{ip}:{actual_port}")
    print("")
    print("  1) Open the URL above on your phone browser (same Wi-Fi / USB tethering),")
    print("     or run: uv run python camera_sender.py --server http://localhost:" + str(actual_port))
    print("  2) Launch Untitled26Dec with: play_no_camera.bat (or uv run python main.py --network-cam)")
    print("  Press Ctrl+C to stop.")
    print("========================================")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Untitled26Dec Camera Bridge Server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
