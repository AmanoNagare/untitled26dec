"""映像取得元に依存しない抽象フレームソースインターフェース。"""

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class FrameSource(ABC):
    """取得元に依存せず最新 BGR フレームを提供する抽象アダプターインターフェース。"""

    @abstractmethod
    def get_latest(self) -> tuple[bool, np.ndarray, int]:
        """(接続生存フラグ, BGR画像, 単調増加シーケンス番号) を返す。"""

    @abstractmethod
    def close(self) -> None:
        """バックグラウンド取得スレッドを停止し、関連リソースを解放する。"""
