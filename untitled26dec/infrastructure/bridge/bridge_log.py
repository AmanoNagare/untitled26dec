"""カメラブリッジ共通のログ出力・User-Agent 要約・LAN IP 検出・URL トークン付与ヘルパー。"""

from __future__ import annotations

import datetime
import socket
import sys
import threading
import urllib.parse

_LOG_LOCK = threading.Lock()


def log_event(category: str, message: str) -> None:
    """タイムスタンプ付きでブリッジの接続・診断ログを標準出力へ即時出力する。"""
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    with _LOG_LOCK: print(f"[{ts}] [{category}] {message}", flush=True)


def emit_log(category: str, message: str) -> None:
    """camera_bridge.log_event がモンキーパッチされている場合はそちら経由で出力する。"""
    bridge_mod = sys.modules.get("camera_bridge")
    hook = getattr(bridge_mod, "log_event", None) if bridge_mod is not None else None
    if callable(hook): hook(category, message)
    else: log_event(category, message)


def summarize_user_agent(ua: str) -> str:
    """User-Agent 文字列から主要ブラウザ種別と OS を簡潔に要約する。"""
    if not ua: return "unknown"
    lower = ua.lower()
    if "duckduckgo" in lower or "ddg/" in lower: browser = "DuckDuckGo"
    elif "firefox" in lower or "fxios" in lower: browser = "Firefox"
    elif "edg" in lower: browser = "Edge"
    elif "opr/" in lower or "opera" in lower: browser = "Opera"
    elif "crios" in lower or "chrome" in lower: browser = "Chrome"
    elif "safari" in lower: browser = "Safari"
    else: browser = ua[:36]

    if "android" in lower: os_name = "Android"
    elif "iphone" in lower or "ipad" in lower or "ios" in lower: os_name = "iOS"
    elif "windows" in lower: os_name = "Windows"
    elif "mac os" in lower or "macintosh" in lower: os_name = "macOS"
    elif "linux" in lower: os_name = "Linux"
    else: os_name = ""

    return f"{browser}/{os_name}" if os_name else browser


def detect_local_ips() -> list[str]:
    """スマホ接続案内用にローカル LAN の IPv4 アドレス候補を取得する。"""
    ips: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."): ips.append(ip)
    except OSError:
        pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = str(info[4][0])
            if ip and not ip.startswith("127.") and ip not in ips: ips.append(ip)
    except OSError:
        pass
    return ips


def _append_token_query(url: str, token: str | None) -> str:
    """トークンが設定されている場合に正規のパス区切り付きで ?token=... を付与する。"""
    if not token: return url
    parts = urllib.parse.urlsplit(url)
    path = parts.path or "/"
    q_prefix = f"{parts.query}&" if parts.query else ""
    new_query = f"{q_prefix}token={urllib.parse.quote(token, safe='')}"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, new_query, parts.fragment))
