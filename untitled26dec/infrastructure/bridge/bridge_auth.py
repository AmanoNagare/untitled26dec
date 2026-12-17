"""カメラブリッジのリクエスト認証・ローカル直接アクセス判定・接続元記述ヘルパー。"""

from __future__ import annotations

import secrets
import urllib.parse
from typing import Any

from untitled26dec.infrastructure.bridge.bridge_log import summarize_user_agent

_PROXY_HEADERS = ("CF-Connecting-IP", "CF-Ray", "X-Forwarded-For", "X-Forwarded-Host", "Forwarded")


def describe_client(handler: Any) -> str:
    """接続元 IP・経路（Tunnel / HTTPS / HTTP）・ブラウザ要約を整形して返す。"""
    cf_ip = (handler.headers.get("CF-Connecting-IP") or "").strip()
    xff = (handler.headers.get("X-Forwarded-For") or "").strip()
    if cf_ip: via, peer = "Tunnel", cf_ip
    elif xff: via, peer = "Proxy", xff.split(",", 1)[0].strip()
    else:
        via = handler._bridge_server.scheme_label
        peer = str(handler.client_address[0]) if handler.client_address else "unknown"
    ua_short = summarize_user_agent(handler.headers.get("User-Agent") or "")
    return f"{peer} via {via} ({ua_short})"


def is_direct_local_request(handler: Any) -> bool:
    """トンネルやプロキシを経由しないローカル PC からの直接アクセスか判定する。"""
    client_ip = str(handler.client_address[0]) if handler.client_address else ""
    if client_ip not in ("127.0.0.1", "::1"): return False
    for hdr in _PROXY_HEADERS:
        if handler.headers.get(hdr): return False
    host_header = (handler.headers.get("Host") or "").strip().lower()
    if not host_header or host_header.startswith("[::1]"): return True
    return host_header.split(":", 1)[0] in ("localhost", "127.0.0.1")


def is_authorized_request(handler: Any) -> bool:
    """認証トークンが設定されている場合にアクセス可否を検証する。"""
    expected = handler._bridge_server.access_token
    if not expected or is_direct_local_request(handler): return True
    provided = (handler.headers.get("X-Bridge-Token") or "").strip()
    if not provided:
        values = urllib.parse.parse_qs(urllib.parse.urlsplit(handler.path).query).get("token")
        if values: provided = values[0].strip()
    if not provided: return False
    return secrets.compare_digest(provided, expected)
