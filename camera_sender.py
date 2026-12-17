"""別 PC の Web カメラまたはダミーテストパターンをカメラブリッジへ送信する CLI。"""

from __future__ import annotations

import argparse
import sys
import time

import cv2

from untitled26dec.infrastructure.sender.frame_encoder import (
    encode_frame_jpeg, generate_dummy_frame, open_local_camera as _open_local_camera,
)
from untitled26dec.infrastructure.sender.persistent_frame_poster import PersistentFramePoster


def parse_args() -> argparse.Namespace:
    """コマンドライン引数を解析する。"""
    desc = "Send local webcam or dummy frames to Untitled26Dec Camera Bridge Server."
    parser = argparse.ArgumentParser(description=desc)
    parser.add_argument("--server", default="http://localhost:8765", help="Bridge server base URL.")
    parser.add_argument("--camera", type=int, default=0, help="Local webcam device index (default: 0).")
    parser.add_argument("--dummy", action="store_true", help="Send animated dummy test-pattern frames.")
    parser.add_argument("--width", type=int, default=640, help="Max frame width in px (default: 640).")
    parser.add_argument("--quality", type=int, default=70, help="JPEG quality 1-100 (default: 70).")
    parser.add_argument("--fps", type=float, default=30.0, help="Target send FPS (default: 30.0).")
    parser.add_argument("--max-frames", type=int, default=0, help="Stop after N frames (0 = unlimited).")
    return parser.parse_args()


def _run_send_loop(args: argparse.Namespace, cap: cv2.VideoCapture | None, poster: PersistentFramePoster) -> tuple[int, int, bool]:
    """指定 FPS ペースでフレームを取得・JPEG 圧縮・送信し、(成功数, 失敗数, 正常終了) を返す。"""
    target_interval = 1.0 / max(1.0, args.fps)
    sent, failed = 0, 0
    t_report = time.perf_counter()
    dummy_h = max(1, int(round(args.width * 9 / 16)))

    while True:
        loop_start = time.perf_counter()
        if args.dummy: frame = generate_dummy_frame(sent, args.width, dummy_h)
        else:
            assert cap is not None
            ok, frame = cap.read()
            if not ok or frame is None:
                print("[Error] Lost local webcam feed.", file=sys.stderr)
                return sent, failed, False

        jpeg = encode_frame_jpeg(frame, args.width, args.quality)
        if poster.post_jpeg(jpeg): sent += 1
        else: failed += 1

        if args.max_frames > 0 and sent >= args.max_frames: return sent, failed, True

        now = time.perf_counter()
        if now - t_report >= 2.0:
            print(f"  sent={sent} frames (errors={failed})")
            t_report = now

        sleep_sec = target_interval - (time.perf_counter() - loop_start)
        if sleep_sec > 0.0: time.sleep(sleep_sec)


def main() -> int:
    """送信クライアントを初期化し、映像フレームをブリッジサーバーへ送信する。"""
    args = parse_args()
    cap: cv2.VideoCapture | None = None
    if not args.dummy:
        cap = _open_local_camera(args.camera, args.width)
        if cap is None:
            print(f"[Error] Could not open local webcam (index {args.camera}). Use --dummy to test without a camera.", file=sys.stderr)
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
        if cap is not None: cap.release()

    print(f"Sender finished: sent={sent}, errors={failed}")
    return 0 if (clean_exit and sent > 0) else 1


__all__ = ["generate_dummy_frame", "encode_frame_jpeg", "PersistentFramePoster", "parse_args", "_open_local_camera", "_run_send_loop", "main"]

if __name__ == "__main__": raise SystemExit(main())
