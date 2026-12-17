"""トンネル公開 URL 抽出・cloudflared 実行ファイル探索・ブリッジサーバー生成ヘルパー。"""

from __future__ import annotations

import json
import re
import shutil
import ssl
from pathlib import Path

from untitled26dec.infrastructure.bridge.bridge_handler import CameraBridgeHandler
from untitled26dec.infrastructure.bridge.bridge_server import CameraBridgeHTTPServer
from untitled26dec.infrastructure.bridge.game_process_controller import GameProcessController
from untitled26dec.infrastructure.bridge.latest_frame_buffer import LatestFrameBuffer
from untitled26dec.infrastructure.bridge.stream_stats_tracker import StreamStatsTracker

_TRYCLOUDFLARE_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)
_LOCALHOSTRUN_RE = re.compile(r"https://[a-z0-9.-]+\.(?:lhr\.life|lhr\.rocks)", re.IGNORECASE)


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
                if addr and "." in addr and "admin.localhost.run" not in addr: return addr if addr.startswith("https://") else f"https://{addr}"
        except json.JSONDecodeError:
            pass
    match = _LOCALHOSTRUN_RE.search(stripped)
    return match.group(0) if match else None


def find_cloudflared_binary(explicit_path: Path | None = None, base_dir: Path | None = None) -> Path | None:
    """cloudflared 実行ファイルの場所を探索して返す（未検出時は None）。"""
    if explicit_path is not None: return explicit_path if explicit_path.is_file() else None
    root = base_dir if base_dir is not None else Path(__file__).resolve().parents[3]
    for candidate in (root / ".tools" / "cloudflared.exe", root / ".tools" / "cloudflared"):
        if candidate.is_file(): return candidate
    found = shutil.which("cloudflared")
    return Path(found) if found else None


def create_bridge_server(host: str = "0.0.0.0", port: int = 8765, cert_path: Path | None = None, key_path: Path | None = None, *, frame_buffer: LatestFrameBuffer | None = None, access_token: str | None = None, https_port: int | None = None, verbose_logs: bool = False, stats_tracker: StreamStatsTracker | None = None, game_controller: GameProcessController | None = None) -> CameraBridgeHTTPServer:
    """カメラブリッジ HTTP（または非ブロッキング TLS 付き HTTPS）サーバーを生成する。"""
    ssl_ctx: ssl.SSLContext | None = None
    scheme_label = "HTTP"
    if cert_path is not None:
        ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        keyfile = str(key_path) if key_path else None
        ssl_ctx.load_cert_chain(certfile=str(cert_path), keyfile=keyfile)
        scheme_label = "HTTPS"
    return CameraBridgeHTTPServer((host, port), CameraBridgeHandler, frame_buffer=frame_buffer, access_token=access_token, https_port=https_port, ssl_context=ssl_ctx, scheme_label=scheme_label, verbose_logs=verbose_logs, stats_tracker=stats_tracker, game_controller=game_controller)
