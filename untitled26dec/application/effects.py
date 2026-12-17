"""判定確定時の波紋・パーティクル・ミス画面フラッシュを管理するエフェクトシステム。"""

from __future__ import annotations

import math
import random

from untitled26dec.domain.constants import COLOR_AMBER, COLOR_CRIMSON, COLOR_EMERALD, JudgeKind
from untitled26dec.domain.models.particle_effect import ParticleEffect
from untitled26dec.domain.models.ripple_effect import RippleEffect


class EffectSystem:
    """波紋リング・パーティクル・ミス画面フラッシュの生成・上限管理・寿命更新を担うクラス。"""

    def __init__(self, max_ripples: int = 24, max_particles: int = 96, seed: int = 42) -> None:
        self._max_ripples = max_ripples
        self._max_particles = max_particles
        self._rng = random.Random(seed)
        self.ripples: list[RippleEffect] = []
        self.particles: list[ParticleEffect] = []
        self.miss_flash_until: float = 0.0

    def clear(self) -> None:
        """全エフェクトとミスフラッシュ状態を初期化する。"""
        self.ripples.clear()
        self.particles.clear()
        self.miss_flash_until = 0.0

    def prune_expired(self, now_perf: float) -> None:
        """寿命を過ぎた波紋とパーティクルを除去する。"""
        if self.ripples: self.ripples = [r for r in self.ripples if now_perf - r.start_time < r.duration]
        if self.particles: self.particles = [p for p in self.particles if now_perf - p.start_time < p.duration]

    def emit_judge_fx(self, x: float, y: float, width: float, judge: JudgeKind, now_perf: float) -> None:
        """判定種別に応じた波紋・パーティクル・ミス画面フラッシュを生成する。"""
        if judge == "clean":
            ripple = RippleEffect(x, y, COLOR_EMERALD, now_perf, 0.46, width * 0.90)
            self._add_ripple(ripple)
            self._spawn_particles(x, y, COLOR_EMERALD, now_perf, 10, False)
        elif judge == "near":
            ripple = RippleEffect(x, y, COLOR_AMBER, now_perf, 0.40, width * 0.70, True)
            self._add_ripple(ripple)
            self._spawn_particles(x, y, COLOR_AMBER, now_perf, 6, False)
        else:
            self.miss_flash_until = max(self.miss_flash_until, now_perf + 0.30)
            self._spawn_particles(x, y, COLOR_CRIMSON, now_perf, 12, True)

    def _add_ripple(self, ripple: RippleEffect) -> None:
        """上限数を守りつつ波紋エフェクトを追加する。"""
        if len(self.ripples) >= self._max_ripples: self.ripples.pop(0)
        self.ripples.append(ripple)

    def _spawn_particles(self, x: float, y: float, color: tuple[int, int, int], now_perf: float, count: int, shard: bool) -> None:
        """指定座標から放射状にパーティクルを生成し、上限超過分は古い順に破棄する。"""
        max_speed = 0.30 if shard else 0.23
        max_size = 9.5 if shard else 6.5
        for _ in range(count):
            angle = self._rng.uniform(0.0, 2.0 * math.pi)
            speed = self._rng.uniform(0.11, max_speed)
            vx = math.cos(angle) * speed
            vy = math.sin(angle) * speed
            dur = self._rng.uniform(0.28, 0.48)
            size = self._rng.uniform(4.5, max_size)
            particle = ParticleEffect(x, y, vx, vy, color, now_perf, dur, size, shard)
            self.particles.append(particle)
        overflow = len(self.particles) - self._max_particles
        if overflow > 0: del self.particles[:overflow]
