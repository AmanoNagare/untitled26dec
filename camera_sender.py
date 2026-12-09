"""別 PC の Web カメラまたはダミーテストパターンをカメラブリッジへ送信する CLI。"""

from __future__ import annotations

import argparse
import http.client
import math
import ssl
import sys
import time
import urllib.parse

import cv2
import numpy as np


def generate_dummy_frame(frame_idx: int, width: int = 640, height: int = 360) -> np.ndarray:
    """物理カメラがない環境で通信テストするためのアニメーション BGR テスト画像を生成する。

    Args:
        frame_idx: ビーコン位置の位相計算と表示番号に使う連番フレーム番号。
        width: 生成するテスト画像の横幅（ピクセル）。
        height: 生成するテスト画像の高さ（ピクセル）。
    """
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :] = (24, 18, 14)

    for x in range(0, width, 64):
        cv2.line(frame, (x, 0), (x, height), (48, 38, 30), 1)
    for y in range(0, height, 60):
        cv2.line(frame, (0, y), (width, y), (48, 38, 30), 1)

    phase = frame_idx * 0.08
    lx = int(width * (0.30 + 0.08 * math.sin(phase)))
    ly = int(height * (0.50 + 0.10 * math.cos(phase * 0.8)))
    rx = int(width * (0.70 - 0.08 * math.sin(phase)))
    ry = int(height * (0.50 - 0.10 * math.cos(phase * 0.8)))

    cv2.circle(frame, (lx, ly), 22, (255, 235, 60), 3, cv2.LINE_AA)
    cv2.circle(frame, (rx, ry), 22, (215, 75, 255), 3, cv2.LINE_AA)
    cv2.putText(
        frame,
        f"Untitled26Dec DUMMY STREAM  #{frame_idx:05d}",
        (16, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (235, 240, 250),
        2,
        cv2.LINE_AA,
    )
    return frame


def encode_frame_jpeg(frame: np.ndarray, max_width: int, quality: int) -> bytes:
    """BGR 画像を最大幅 max_width 以下に縮小し、指定品質の JPEG バイト列へ圧縮する。

    Args:
        frame: 送信元となる BGR 画像配列。
        max_width: 縮小上限の横幅（ピクセル、0 以下なら縮小しない）。
        quality: JPEG 圧縮品質（1〜100、低いほど軽量）。
    """
    fh, fw = frame.shape[:2]
    if fw > max_width > 0:
        scale = max_width / fw
        resized = cv2.resize(
            frame, (max_width, max(1, int(round(fh * scale)))), interpolation=cv2.INTER_LINEAR
        )
    else:
        resized = frame

    ok, buf = cv2.imencode(".jpg", resized, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("Failed to JPEG-encode frame.")
    return buf.tobytes()


class PersistentFramePoster:
    """Keep-Alive 接続と自動再接続を使って /frame へ JPEG を連続 POST するクライアント。"""

    def __init__(self, server_url: str, timeout: float = 3.0) -> None:
        """送信先 URL とタイムアウトを設定してクライアントを初期化する。

        Args:
            server_url: ブリッジサーバーのベース URL（例: "http://192.168.1.10:8765"）。
            timeout: 1リクエストあたりの接続・応答タイムアウト秒数。
        """
        parsed = urllib.parse.urlparse(server_url.rstrip("/"))
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError(f"Invalid server URL: {server_url}")
        self._scheme = parsed.scheme
        self._host = parsed.hostname
        self._port = parsed.port or (443 if self._scheme == "https" else 80)
        base_path = parsed.path.rstrip("/")
        self._endpoint = base_path if base_path.endswith("/frame") else f"{base_path}/frame"
        self._timeout = timeout
        self._conn: http.client.HTTPConnection | None = None

    def _connect(self) -> http.client.HTTPConnection:
        """HTTP または HTTPS 接続を確立する。"""
        if self._scheme == "https":
            ctx = ssl._create_unverified_context()
            return http.client.HTTPSConnection(self._host, self._port, timeout=self._timeout, context=ctx)
        return http.client.HTTPConnection(self._host, self._port, timeout=self._timeout)

    def post_jpeg(self, jpeg_bytes: bytes) -> bool:
        """JPEG バイト列を POST 送信する（切断時は最大1回再接続してリトライ）。

        Args:
            jpeg_bytes: encode_frame_jpeg() で生成した JPEG 圧縮済みデータ。
        """
        for _ in range(2):
            try:
                if self._conn is None:
                    self._conn = self._connect()
                self._conn.request(
                    "POST",
                    self._endpoint,
                    body=jpeg_bytes,
                    headers={
                        "Content-Type": "image/jpeg",
                        "Content-Length": str(len(jpeg_bytes)),
                        "Connection": "keep-alive",
                    },
                )
                resp = self._conn.getresponse()
                resp.read()
                return 200 <= resp.status < 300
            except OSError:
                self.close()
        return False

    def close(self) -> None:
        """現在の HTTP 接続を安全に閉じる。"""
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None


def parse_args() -> argparse.Namespace:
    """コマンドライン引数を解析する。"""
    parser = argparse.ArgumentParser(
        description="Send local webcam or dummy frames to Untitled26Dec Camera Bridge Server."
    )
    parser.add_argument("--server", default="http://localhost:8765", help="Bridge server base URL.")
    parser.add_argument("--camera", type=int, default=0, help="Local webcam device index (default: 0).")
    parser.add_argument("--dummy", action="store_true", help="Send animated dummy test-pattern frames.")
    parser.add_argument("--width", type=int, default=640, help="Max frame width in px (default: 640).")
    parser.add_argument("--quality", type=int, default=70, help="JPEG quality 1-100 (default: 70).")
    parser.add_argument("--fps", type=float, default=30.0, help="Target send FPS (default: 30.0).")
    parser.add_argument("--max-frames", type=int, default=0, help="Stop after N frames (0 = unlimited).")
    return parser.parse_args()


def _open_local_camera(device_index: int, width: int) -> cv2.VideoCapture | None:
    """ローカル Web カメラを開き、初回フレーム読込まで確認して返す。"""
    backends = [cv2.CAP_DSHOW, cv2.CAP_ANY] if sys.platform == "win32" else [cv2.CAP_ANY]
    for backend in backends:
        cap = cv2.VideoCapture(device_index, backend)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(round(width * 9 / 16)))
            ok, frame = cap.read()
            if ok and frame is not None and frame.size > 0:
                return cap
        cap.release()
    return None


def _run_send_loop(
    args: argparse.Namespace, cap: cv2.VideoCapture | None, poster: PersistentFramePoster
) -> tuple[int, int, bool]:
    """指定 FPS ペースでフレームを取得・JPEG 圧縮・送信し、(成功数, 失敗数, 正常終了) を返す。"""
    target_interval = 1.0 / max(1.0, args.fps)
    sent, failed = 0, 0
    t_report = time.perf_counter()
    dummy_h = max(1, int(round(args.width * 9 / 16)))

    while True:
        loop_start = time.perf_counter()
        if args.dummy:
            frame = generate_dummy_frame(sent, width=args.width, height=dummy_h)
        else:
            assert cap is not None
            ok, frame = cap.read()
            if not ok or frame is None:
                print("[Error] Lost local webcam feed.", file=sys.stderr)
                return sent, failed, False

        jpeg = encode_frame_jpeg(frame, args.width, args.quality)
        if poster.post_jpeg(jpeg):
            sent += 1
        else:
            failed += 1

        if args.max_frames > 0 and sent >= args.max_frames:
            return sent, failed, True

        now = time.perf_counter()
        if now - t_report >= 2.0:
            print(f"  sent={sent} frames (errors={failed})")
            t_report = now

        sleep_sec = target_interval - (time.perf_counter() - loop_start)
        if sleep_sec > 0.0:
            time.sleep(sleep_sec)


def main() -> int:
    """送信クライアントを初期化し、映像フレームをブリッジサーバーへ送信する。"""
    args = parse_args()
    cap: cv2.VideoCapture | None = None
    if not args.dummy:
        cap = _open_local_camera(args.camera, args.width)
        if cap is None:
            print(
                f"[Error] Could not open local webcam (index {args.camera}). "
                "Use --dummy to test without a camera.",
                file=sys.stderr,
            )
            return 1

    poster = PersistentFramePoster(args.server)
    mode_str = "DUMMY" if args.dummy else f"CAMERA #{args.camera}"
    print(f"Untitled26Dec Camera Sender [{mode_str}] -> {args.server} ({args.width}px, Q={args.quality}, {args.fps:g} FPS)")

    sent, failed, clean_exit = 0, 0, True
    try:
        sent, failed, clean_exit = _run_send_loop(args, cap, poster)
    except KeyboardInterrupt:
        pass
    finally:
        poster.close()
        if cap is not None:
            cap.release()

    print(f"Sender finished: sent={sent}, errors={failed}")
    return 0 if (clean_exit and sent > 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
