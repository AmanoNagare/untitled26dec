"""カメラブリッジへの HTTP/HTTPS 疎通確認・JPEG デコード・MJPEG ヘッダ解析ヘルパー。"""

from __future__ import annotations

import http.client
import ssl
import threading

import cv2
import numpy as np


def open_http_conn(scheme: str, host: str, port: int, timeout: float) -> http.client.HTTPConnection:
    """HTTP または自己署名証明書対応 HTTPS コネクションを生成する。"""
    if scheme == "https":
        ctx = ssl._create_unverified_context()
        return http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
    return http.client.HTTPConnection(host, port, timeout=timeout)


def safe_close_conn(conn: http.client.HTTPConnection | None) -> None:
    """例外を握りつぶしつつ HTTP コネクションを安全に閉じる。"""
    if conn is None: return
    try:
        conn.close()
    except Exception:
        pass


def decode_jpeg(jpeg_bytes: bytes) -> np.ndarray | None:
    """JPEG バイト列を OpenCV の BGR 画像配列へデコードする。"""
    arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
    if arr.size == 0: return None
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    return img if (img is not None and img.size > 0) else None


def probe_bridge(scheme: str, host: str, port: int, base_path: str, timeout: float) -> tuple[bool, np.ndarray | None]:
    """/frame および /health へ疎通確認を行い、受信済み初期フレームがあれば取得する。"""
    probe_path = base_path if base_path.endswith(("/frame", "/frame.jpg")) else f"{base_path}/frame"
    skip_health = base_path.endswith(("/frame", "/frame.jpg", "/stream.mjpg"))
    health_path = "" if skip_health else f"{base_path}/health"
    conn: http.client.HTTPConnection | None = None
    try:
        conn = open_http_conn(scheme, host, port, timeout)
        conn.request("GET", probe_path)
        resp = conn.getresponse()
        body = resp.read()
        if resp.status == 200 and body: return True, decode_jpeg(body)
        if resp.status == 204: return True, None
        if health_path:
            conn.close()
            conn = open_http_conn(scheme, host, port, timeout)
            conn.request("GET", health_path)
            resp2 = conn.getresponse()
            resp2.read()
            return (200 <= resp2.status < 300), None
        return False, None
    except OSError:
        return False, None
    finally:
        safe_close_conn(conn)


def read_mjpeg_part_length(resp: http.client.HTTPResponse, stopped: threading.Event) -> int:
    """MJPEG 各パートのヘッダから Content-Length を読み取る。"""
    content_length = 0
    while not stopped.is_set():
        hdr = resp.readline()
        if not hdr or hdr in (b"\r\n", b"\n"): break
        if hdr.lower().startswith(b"content-length:"):
            try:
                content_length = int(hdr.split(b":", 1)[1].strip())
            except ValueError:
                content_length = 0
    return content_length
