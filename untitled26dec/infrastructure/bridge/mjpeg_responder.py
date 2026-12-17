"""multipart/x-mixed-replace 形式の MJPEG ストリーム配信ハンドラ。"""

from __future__ import annotations

from http import HTTPStatus
from typing import Any


def serve_mjpeg_stream(handler: Any) -> None:
    """最新フレーム更新のたびに multipart/x-mixed-replace で MJPEG 配信する。"""
    desc = handler._client_descriptor()
    handler._emit_log("GAME", f"MJPEG viewer connected: {desc}")
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", "multipart/x-mixed-replace; boundary=untitled26decframe")
    handler.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
    handler.send_header("Connection", "close")
    handler.end_headers()
    last_seq = 0
    try:
        while True:
            jpeg, seq = handler._buffer.wait_for_next(last_seq, timeout=0.5)
            if jpeg is None or seq == last_seq: continue
            last_seq = seq
            hdr_head = b"--untitled26decframe\r\nContent-Type: image/jpeg\r\n"
            hdr_len = f"Content-Length: {len(jpeg)}\r\nX-Frame-Seq: {seq}\r\n\r\n".encode("ascii")
            handler.wfile.write(hdr_head + hdr_len)
            handler.wfile.write(jpeg)
            handler.wfile.write(b"\r\n")
            handler.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
        handler._emit_log("GAME", f"MJPEG viewer disconnected: {desc}")
