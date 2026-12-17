"""RFC 6455 バイナリ WebSocket (/ws) のハンドシェイク・フレーム解析・受信ループ実装。"""

from __future__ import annotations

import base64
import hashlib
import struct
from collections.abc import Callable
from http import HTTPStatus
from typing import Any

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _unmask_ws_payload(data: bytes, mask: bytes) -> bytes:
    """RFC 6455 クライアントフレームの 4 バイトマスクを C 速度で高速解除する。"""
    if not data: return b""
    n = len(data)
    repeated = (mask * ((n // 4) + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(repeated, "big")).to_bytes(n, "big")


def _read_exact(stream: Any, length: int) -> bytes | None:
    """ストリームから厳密に length バイトを読み取る（EOF 時は None）。"""
    if length == 0: return b""
    chunks: list[bytes] = []
    remaining = length
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk: return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _encode_ws_frame(opcode: int, payload: bytes = b"") -> bytes:
    """サーバー→クライアント向け（マスクなし）RFC 6455 WebSocket フレームを生成する。"""
    header = bytearray([0x80 | (opcode & 0x0F)])
    n = len(payload)
    if n < 126: header.append(n)
    elif n < 65536:
        header.append(126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", n))
    return bytes(header) + payload


def _read_ws_frame(rfile: Any, wfile: Any, max_bytes: int) -> tuple[bool, int, bytes] | None:
    """1フレーム分の RFC 6455 ヘッダ・マスク・ペイロードを読み取る（切断時は None）。"""
    hdr = _read_exact(rfile, 2)
    if hdr is None: return None
    b1, b2 = hdr[0], hdr[1]
    fin, opcode, masked, length = bool(b1 & 0x80), b1 & 0x0F, bool(b2 & 0x80), b2 & 0x7F

    if length == 126:
        ext = _read_exact(rfile, 2)
        if ext is None: return None
        length = struct.unpack("!H", ext)[0]
    elif length == 127:
        ext = _read_exact(rfile, 8)
        if ext is None: return None
        length = struct.unpack("!Q", ext)[0]

    if length > max_bytes:
        wfile.write(_encode_ws_frame(0x8))
        wfile.flush()
        return None

    mask_key = _read_exact(rfile, 4) if masked else b""
    if masked and mask_key is None: return None
    payload = _read_exact(rfile, length)
    if payload is None: return None
    if masked and mask_key: payload = _unmask_ws_payload(payload, mask_key)
    return fin, opcode, payload


def serve_websocket_stream(handler: Any, on_binary_frame: Callable[[bytes], None], max_bytes: int) -> None:
    """WebSocket アップグレードを完了し、バイナリ JPEG フレームを連続受信する。"""
    ws_key = (handler.headers.get("Sec-WebSocket-Key") or "").strip()
    upgrade = (handler.headers.get("Upgrade") or "").strip().lower()
    if not ws_key or upgrade != "websocket":
        handler._send_bytes(HTTPStatus.BAD_REQUEST, "text/plain; charset=utf-8", b"WebSocket upgrade required.\n")
        return

    accept_raw = hashlib.sha1((ws_key + _WS_GUID).encode("ascii")).digest()
    accept = base64.b64encode(accept_raw).decode("ascii")
    handshake = f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n"
    handler.wfile.write(handshake.encode("ascii"))
    handler.wfile.flush()
    handler.close_connection = True

    desc = handler._client_descriptor()
    handler._emit_log("WS", f"WebSocket camera stream connected: {desc}")
    fragments: list[bytes] = []
    frag_opcode = 0
    try:
        while True:
            frame = _read_ws_frame(handler.rfile, handler.wfile, max_bytes)
            if frame is None: break
            fin, opcode, payload = frame
            if opcode == 0x8:
                try:
                    handler.wfile.write(_encode_ws_frame(0x8))
                    handler.wfile.flush()
                except OSError:
                    pass
                break
            if opcode == 0x9:
                handler.wfile.write(_encode_ws_frame(0xA, payload[:125]))
                handler.wfile.flush()
                continue
            if opcode == 0xA: continue
            if opcode in (0x1, 0x2):
                if not fin:
                    frag_opcode, fragments = opcode, [payload]
                    continue
                message_opcode, message_bytes = opcode, payload
            elif opcode == 0x0:
                fragments.append(payload)
                if not fin: continue
                message_opcode, message_bytes = frag_opcode, b"".join(fragments)
                fragments.clear()
            else: continue
            if message_opcode == 0x2 and message_bytes: on_binary_frame(message_bytes)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
        pass
    finally:
        handler._emit_log("WS", f"WebSocket camera stream disconnected: {desc}")
