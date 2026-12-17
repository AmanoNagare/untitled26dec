"""スマホブラウザや別 PC から映像を受信・中継するカメラブリッジ CLI・互換ファサード。"""

from __future__ import annotations

from untitled26dec.infrastructure.bridge.bridge_cli import (
    _start_auto_https_server, _start_terminal_hotkey_listener, parse_args, run_bridge_cli,
)
from untitled26dec.infrastructure.bridge.bridge_handler import CameraBridgeHandler, _PROXY_HEADERS, _PUBLIC_ICON_PATHS
from untitled26dec.infrastructure.bridge.bridge_log import (
    _append_token_query, detect_local_ips, log_event, summarize_user_agent,
)
from untitled26dec.infrastructure.bridge.bridge_server import CameraBridgeHTTPServer
from untitled26dec.infrastructure.bridge.cloudflare_tunnel import CloudflareQuickTunnel
from untitled26dec.infrastructure.bridge.game_process_controller import GameProcessController
from untitled26dec.infrastructure.bridge.latest_frame_buffer import LatestFrameBuffer
from untitled26dec.infrastructure.bridge.localhost_run_tunnel import LocalhostRunTunnel
from untitled26dec.infrastructure.bridge.stream_stats_tracker import StreamStatsTracker
from untitled26dec.infrastructure.bridge.tunnel_discovery import (
    create_bridge_server, extract_localhost_run_url, extract_trycloudflare_url, find_cloudflared_binary,
)
from untitled26dec.infrastructure.bridge.ws_protocol import (
    _WS_GUID, _encode_ws_frame, _read_exact, _unmask_ws_payload,
)


def main() -> int:
    """カメラブリッジサーバーを起動するエントリーポイント。"""
    return run_bridge_cli()


__all__ = [
    "_WS_GUID", "_PUBLIC_ICON_PATHS", "_PROXY_HEADERS",
    "log_event", "summarize_user_agent", "detect_local_ips", "_append_token_query",
    "_unmask_ws_payload", "_read_exact", "_encode_ws_frame",
    "LatestFrameBuffer", "StreamStatsTracker", "GameProcessController",
    "CameraBridgeHTTPServer", "CameraBridgeHandler", "create_bridge_server",
    "extract_trycloudflare_url", "extract_localhost_run_url", "find_cloudflared_binary",
    "CloudflareQuickTunnel", "LocalhostRunTunnel",
    "parse_args", "_start_auto_https_server", "_start_terminal_hotkey_listener", "main",
]

if __name__ == "__main__": raise SystemExit(main())
