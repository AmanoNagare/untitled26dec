"""立てた人差し指の 1.0 秒ホバー決定とマウスクリック判定を管理する UI コントローラ。"""

from __future__ import annotations

from untitled26dec.domain.constants import HandSide
from untitled26dec.domain.math_utils import clamp
from untitled26dec.domain.models import FingerState, UIButtonSpec


class HoverUIController:
    """立てた人差し指の 1.0 秒ホバー決定とマウスクリック判定を管理する UI コントローラ。"""

    HOVER_DURATION_SEC = 1.0
    COOLDOWN_SEC = 0.45

    def __init__(self) -> None:
        self.progress: dict[str, float] = {}
        self._cooldown_until: float = 0.0
        self._last_update: float | None = None

    def clear(self, now_perf: float | None = None) -> None:
        """全ボタンのホバー進捗をリセットし、誤連続入力を防ぐクールダウンを設定する。"""
        self.progress.clear()
        if now_perf is not None:
            self._cooldown_until = now_perf + self.COOLDOWN_SEC
            self._last_update = now_perf

    @staticmethod
    def _contains(rect: tuple[float, float, float, float], x: float, y: float) -> bool:
        """正規化座標 (x, y) が矩形 (rx, ry, rw, rh) の内側にあるか判定する。"""
        rx, ry, rw, rh = rect
        return rx <= x <= rx + rw and ry <= y <= ry + rh

    def hit_test(self, buttons: list[UIButtonSpec], norm_x: float, norm_y: float) -> str | None:
        """指定した正規化座標に重なるボタン ID を返す（該当なしなら None）。"""
        for btn in buttons:
            if self._contains(btn.rect, norm_x, norm_y): return btn.button_id
        return None

    def update_hover(self, buttons: list[UIButtonSpec], fingers: dict[HandSide, FingerState], now_perf: float) -> str | None:
        """各ボタンのホバーゲージを増減し、1.0 秒満了したボタン ID があれば返す。"""
        dt = 0.0 if self._last_update is None else clamp(now_perf - self._last_update, 0.0, 0.1)
        self._last_update = now_perf

        active_ids = {b.button_id for b in buttons}
        stale_ids = [bid for bid in self.progress if bid not in active_ids]
        for stale_id in stale_ids: del self.progress[stale_id]

        if now_perf < self._cooldown_until:
            for bid in active_ids: self.progress[bid] = 0.0
            return None

        triggered: str | None = None
        for btn in buttons:
            hovered = any(fingers[s].detected and fingers[s].active and self._contains(btn.rect, fingers[s].x, fingers[s].y) for s in ("left", "right"))
            cur = self.progress.get(btn.button_id, 0.0)
            if hovered:
                cur = min(1.0, cur + dt / self.HOVER_DURATION_SEC)
                if cur >= 1.0 and triggered is None: triggered = btn.button_id
            else: cur = max(0.0, cur - dt * 2.5)
            self.progress[btn.button_id] = cur

        if triggered is not None: self.clear(now_perf)
        return triggered
