"""MediaPipe HandLandmarker モデルの自動ダウンロードおよびパス管理。"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[3] / "models" / "hand_landmarker.task"
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"


def ensure_hand_landmarker_model(model_path: Path = DEFAULT_MODEL_PATH) -> Path:
    """MediaPipe HandLandmarker モデルが存在しなければ自動ダウンロードしてパスを返す。"""
    if model_path.exists() and model_path.stat().st_size > 0: return model_path

    model_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading MediaPipe HandLandmarker model to {model_path} ...", file=sys.stderr)
    try:
        urllib.request.urlretrieve(MODEL_URL, model_path)
    except Exception as exc:
        if model_path.exists(): model_path.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download hand_landmarker.task from {MODEL_URL}: {exc}") from exc
    return model_path
