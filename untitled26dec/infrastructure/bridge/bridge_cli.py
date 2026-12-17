"""カメラブリッジ CLI の引数解析・HTTPS 副待受・ホットキー監視・メイン実行ループ。"""

from __future__ import annotations

import argparse
import secrets
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from untitled26dec.infrastructure.bridge.bridge_log import detect_local_ips, emit_log
from untitled26dec.infrastructure.bridge.bridge_server import CameraBridgeHTTPServer
from untitled26dec.infrastructure.bridge.bridge_startup import print_startup_banner, start_requested_tunnel
from untitled26dec.infrastructure.bridge.game_process_controller import GameProcessController
from untitled26dec.infrastructure.bridge.latest_frame_buffer import LatestFrameBuffer
from untitled26dec.infrastructure.bridge.stream_stats_tracker import StreamStatsTracker
from untitled26dec.infrastructure.bridge.tunnel_discovery import create_bridge_server
from untitled26dec.infrastructure.tls_certs import ensure_self_signed_cert

_DEFAULT_CERT_DIR = Path(__file__).resolve().parents[3] / ".certs"


def parse_args() -> argparse.Namespace:
    """コマンドライン引数を解析する。"""
    desc = "Untitled26Dec Camera Bridge Server (receives frames from phone browser or camera_sender.py)."
    parser = argparse.ArgumentParser(description=desc)
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0).")
    parser.add_argument("--port", type=int, default=8765, help="Bind HTTP port (default: 8765).")
    parser.add_argument("--https-port", type=int, default=8766, help="Auto self-signed HTTPS port for LAN browsers (default: 8766, 0 for ephemeral).")
    parser.add_argument("--no-https", action="store_true", help="Disable the automatic secondary self-signed HTTPS listener.")
    parser.add_argument("--cert", type=Path, default=None, help="Optional TLS certificate PEM for HTTPS.")
    parser.add_argument("--key", type=Path, default=None, help="Optional TLS private key PEM for HTTPS.")
    parser.add_argument("--cert-dir", type=Path, default=_DEFAULT_CERT_DIR, help="Directory for auto-generated self-signed TLS certificates.")
    parser.add_argument("--tunnel", action="store_true", help="Start trusted HTTPS tunnel (works on Firefox / DuckDuckGo / Safari).")
    parser.add_argument("--tunnel-provider", choices=("auto", "cloudflare", "localhost.run"), default="auto", help="Tunnel provider: auto, cloudflare, or localhost.run.")
    parser.add_argument("--cloudflared", type=Path, default=None, help="Optional explicit path to cloudflared executable.")
    parser.add_argument("--token", type=str, default=None, help="Optional explicit access token for remote/tunnel requests.")
    parser.add_argument("--no-token", action="store_true", help="Disable automatic one-time token authentication even in --tunnel mode.")
    parser.add_argument("--no-qr", action="store_true", help="Disable terminal QR code display.")
    parser.add_argument("--quiet", action="store_true", help="Suppress live connection and phone diagnostic logs.")
    parser.add_argument("--auto-play", action="store_true", help="Auto-launch Untitled26Dec when Start Camera is tapped (and stop on Stop), plus [P]/[S]/[Q] keys.")
    return parser.parse_args()


def _start_auto_https_server(host: str, requested_port: int, cert_dir: Path, local_ips: list[str], shared_buffer: LatestFrameBuffer, access_token: str | None, verbose_logs: bool, stats_tracker: StreamStatsTracker, game_controller: GameProcessController | None) -> tuple[CameraBridgeHTTPServer | None, threading.Thread | None]:
    """LAN ブラウザ向けに自己署名証明書付き HTTPS サーバーを副待受で起動する。"""
    try:
        cert_path, key_path = ensure_self_signed_cert(cert_dir, extra_ips=local_ips)
    except Exception as exc:
        print(f"[Warning] Auto self-signed HTTPS setup skipped: {exc}")
        return None, None

    https_server: CameraBridgeHTTPServer | None = None
    for port_candidate in (requested_port, 0):
        try:
            https_server = create_bridge_server(host, port_candidate, cert_path, key_path, frame_buffer=shared_buffer, access_token=access_token, verbose_logs=verbose_logs, stats_tracker=stats_tracker, game_controller=game_controller)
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


def _start_terminal_hotkey_listener(game_controller: GameProcessController, on_quit: Callable[[], None], stop_event: threading.Event) -> threading.Thread | None:
    """Windows コンソール上で [P] 起動・[S] 停止・[Q] 終了キーを非同期監視する。"""
    if sys.platform != "win32" or not sys.stdin.isatty(): return None

    def _loop() -> None:
        import msvcrt

        while not stop_event.is_set():
            if msvcrt.kbhit():
                key = msvcrt.getwch().lower()
                if key == "p" and not game_controller.start(trigger="keyboard:P"): emit_log("AUTOPLAY", "Untitled26Dec is already running.")
                elif key == "s" and not game_controller.stop(trigger="keyboard:S"): emit_log("AUTOPLAY", "Untitled26Dec is not currently running.")
                elif key == "q":
                    emit_log("AUTOPLAY", "Quit requested via keyboard [Q].")
                    on_quit()
                    return
            stop_event.wait(0.08)

    thread = threading.Thread(target=_loop, daemon=True)
    thread.start()
    return thread


def run_bridge_cli() -> int:
    """ブリッジサーバーを起動し、接続 URL・QR コード・リアルタイム接続ログを表示して待機する。"""
    args = parse_args()
    verbose_logs = not args.quiet
    local_ips = detect_local_ips()
    access_token: str | None = None
    if not args.no_token:
        if args.token: access_token = args.token.strip() or None
        elif args.tunnel: access_token = secrets.token_urlsafe(18)

    shared_buffer, shared_stats = LatestFrameBuffer(), StreamStatsTracker(enabled=verbose_logs)
    https_server, https_thread = None, None
    primary_scheme = "https" if args.cert else "http"
    primary_server = create_bridge_server(args.host, args.port, args.cert, args.key, frame_buffer=shared_buffer, access_token=access_token, verbose_logs=verbose_logs, stats_tracker=shared_stats)
    actual_port = primary_server.server_address[1]

    manual_controller = GameProcessController(f"{primary_scheme}://127.0.0.1:{actual_port}", verbose_logs=verbose_logs)
    auto_controller = manual_controller if args.auto_play else None
    primary_server.game_controller = auto_controller

    if args.cert is None and not args.no_https:
        https_server, https_thread = _start_auto_https_server(args.host, args.https_port, args.cert_dir, local_ips, shared_buffer, access_token, verbose_logs, shared_stats, auto_controller)
        if https_server is not None:
            actual_https_port = https_server.server_address[1]
            primary_server.https_port = https_server.https_port = actual_https_port

    tunnel, tunnel_url, ok = start_requested_tunnel(args, actual_port, access_token, verbose_logs)
    if not ok:
        primary_server.server_close()
        if https_server is not None:
            https_server.shutdown()
            https_server.server_close()
        return 1

    print_startup_banner(args, primary_scheme, actual_port, https_server, tunnel_url, local_ips, access_token)
    hotkey_stop = threading.Event()
    on_quit = lambda: threading.Thread(target=primary_server.shutdown, daemon=True).start()
    _start_terminal_hotkey_listener(manual_controller, on_quit, hotkey_stop)
    try:
        primary_server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Untitled26Dec Camera Bridge Server...")
    finally:
        hotkey_stop.set()
        manual_controller.stop(trigger="bridge_shutdown")
        if tunnel is not None: tunnel.stop()
        primary_server.server_close()
        if https_server is not None:
            https_server.shutdown()
            https_server.server_close()
        if https_thread is not None: https_thread.join(timeout=2.0)
    return 0
