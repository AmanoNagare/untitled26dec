"""カメラ開始／停止やキーボード [P]/[S] に連動してゲーム本体を自動起動・終了する管理クラス。"""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from untitled26dec.infrastructure.bridge.bridge_log import emit_log


class GameProcessController:
    """カメラ開始／停止やキーボード [P]/[S] に連動して Untitled26Dec 本体を自動起動・終了する管理クラス。"""

    def __init__(self, local_url: str, *, project_dir: Path | None = None, verbose_logs: bool = True, spawn_fn: Callable[[list[str]], Any] | None = None) -> None:
        self._local_url = local_url
        default_root = Path(__file__).resolve().parents[3]
        self._project_dir = project_dir if project_dir is not None else default_root
        self._verbose_logs = verbose_logs
        self._spawn_fn = spawn_fn
        self._lock = threading.Lock()
        self._proc: Any = None
        self._suppress_frame_autostart_until: float = 0.0

    @property
    def is_running(self) -> bool:
        """ゲーム本体プロセスが現在稼働中なら True を返す。"""
        with self._lock: return self._proc is not None and self._proc.poll() is None

    def _build_command(self) -> list[str]:
        """Untitled26Dec 本体をネットワークカメラモードで起動するコマンド列を返す。"""
        main_script = self._project_dir / "main.py"
        return [sys.executable, str(main_script), "--network-cam", "--network-url", self._local_url]

    def start(self, trigger: str = "manual", *, from_frame: bool = False) -> bool:
        """ゲーム本体が未起動であれば自動起動する。"""
        with self._lock:
            if from_frame and time.monotonic() < self._suppress_frame_autostart_until: return False
            if self._proc is not None and self._proc.poll() is None: return False
            cmd = self._build_command()
            if self._spawn_fn is not None: self._proc = self._spawn_fn(cmd)
            else: self._proc = subprocess.Popen(cmd, cwd=str(self._project_dir))
            pid = getattr(self._proc, "pid", None)
        if self._verbose_logs: emit_log("AUTOPLAY", f"Launched Untitled26Dec (trigger={trigger}, pid={pid})")
        return True

    def stop(self, trigger: str = "manual") -> bool:
        """稼働中のゲーム本体プロセスを安全に終了する。"""
        with self._lock:
            self._suppress_frame_autostart_until = time.monotonic() + 2.5
            proc = self._proc
            self._proc = None
        if proc is None or proc.poll() is not None: return False
        try:
            proc.terminate()
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2.0)
        except OSError:
            pass
        if self._verbose_logs: emit_log("AUTOPLAY", f"Stopped Untitled26Dec (trigger={trigger})")
        return True
