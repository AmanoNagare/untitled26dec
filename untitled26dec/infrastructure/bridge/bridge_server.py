"""非ブロッキング TLS・共有フレームバッファ・認証トークンを保持するカメラブリッジ HTTP サーバー。"""

from __future__ import annotations

import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from untitled26dec.infrastructure.bridge.bridge_log import emit_log
from untitled26dec.infrastructure.bridge.game_process_controller import GameProcessController
from untitled26dec.infrastructure.bridge.latest_frame_buffer import LatestFrameBuffer
from untitled26dec.infrastructure.bridge.stream_stats_tracker import StreamStatsTracker


class CameraBridgeHTTPServer(ThreadingHTTPServer):
    """共有の LatestFrameBuffer・認証トークン・非ブロッキング TLS・自動起動制御を保持するサーバー。"""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], handler_cls: type[BaseHTTPRequestHandler], *, frame_buffer: LatestFrameBuffer | None = None, access_token: str | None = None, https_port: int | None = None, ssl_context: ssl.SSLContext | None = None, scheme_label: str = "HTTP", verbose_logs: bool = True, stats_tracker: StreamStatsTracker | None = None, game_controller: GameProcessController | None = None) -> None:
        self.frame_buffer = frame_buffer if frame_buffer is not None else LatestFrameBuffer()
        self.access_token = access_token or None
        self.https_port = https_port
        self.ssl_context = ssl_context
        self.scheme_label = scheme_label
        self.verbose_logs = verbose_logs
        self.stats_tracker = stats_tracker if stats_tracker is not None else StreamStatsTracker(enabled=verbose_logs)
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
                    hint = "(ブラウザが自己署名証明書を拒否/中断した可能性があります → DuckDuckGo/Firefox は no_camera_tunnel.bat を推奨)"
                    emit_log("TLS-ERROR", f"Handshake failed from {ip}: {exc} {hint}")
                self.shutdown_request(request)
                return
            except OSError as exc:
                if self.verbose_logs:
                    ip = client_address[0] if client_address else "unknown"
                    emit_log("TLS-ERROR", f"Socket closed during TLS handshake from {ip}: {exc}")
                self.shutdown_request(request)
                return

        super().process_request_thread(conn, client_address)
