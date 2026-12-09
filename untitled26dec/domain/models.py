"""ドメイン層の値オブジェクト・ランタイムモデル・色定数・補間ユーティリティ。"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

# 組み込みステージの既定表示順とタイミング関連の定数
STAGE_ORDER: tuple[str, ...] = ("easy", "normal", "hard")
MIN_LEAD_TIME_SEC = 1.8
MIN_AUTO_LEAD_IN_SEC = 2.0
DEFAULT_LEAD_IN_SEC = 2.5
DEFAULT_OUTRO_SEC = 2.0

# UI・判定フィードバック用の RGB カラーパレット
COLOR_BG_DARK = (10, 13, 20)
COLOR_PANEL_BG = (18, 22, 32)
COLOR_PANEL_BG_HOVER = (28, 35, 50)
COLOR_PANEL_BORDER = (72, 84, 108)
COLOR_TEXT_PRIMARY = (242, 246, 255)
COLOR_TEXT_SECONDARY = (150, 162, 184)
COLOR_TEXT_MUTED = (108, 118, 138)

COLOR_LEFT_CYAN = (60, 235, 255)
COLOR_RIGHT_MAGENTA = (255, 75, 215)
COLOR_EMERALD = (65, 235, 135)
COLOR_AMBER = (255, 185, 45)
COLOR_CRIMSON = (255, 70, 85)
COLOR_WHITE = (245, 248, 255)
COLOR_DIM = (100, 108, 126)

# カスタムステージにアクセント色未指定時に割り当てる候補色
CUSTOM_STAGE_ACCENTS: tuple[tuple[int, int, int], ...] = (
    (95, 205, 255),
    (190, 125, 255),
    (255, 115, 195),
    (80, 230, 190),
    (255, 160, 90),
)

JudgeKind = Literal["pending", "clean", "near", "miss"]
TunnelLiveZone = Literal["idle", "clean", "near", "outside", "miss"]
HandSide = Literal["left", "right"]
GameState = Literal["menu", "playing", "result"]


def clamp(value: float, low: float, high: float) -> float:
    """数値を指定区間内に制限して返す。

    Args:
        value: 制限対象となる元の数値。
        low: 許容する下限値。
        high: 許容する上限値。
    """
    return max(low, min(high, value))


def catmull_rom(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    """4制御点から Catmull-Rom スプライン補間値を計算する。

    Args:
        p0: 始点の一つ前の制御点座標。
        p1: 補間区間の始点座標（t=0.0 に対応）。
        p2: 補間区間の終点座標（t=1.0 に対応）。
        p3: 終点の一つ次の制御点座標。
        t: 区間内の補間比率 (0.0〜1.0)。
    """
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )


def blend_rgb(
    c1: tuple[int, int, int], c2: tuple[int, int, int], factor: float
) -> tuple[int, int, int]:
    """2つの RGB 色を指定比率で線形合成する。

    Args:
        c1: 基準となる開始側の RGB タプル (0〜255)。
        c2: 合成先となる目標側の RGB タプル (0〜255)。
        factor: c2 を混ぜる割合 (0.0 で c1、1.0 で c2)。
    """
    f = clamp(factor, 0.0, 1.0)
    return (
        int(c1[0] + (c2[0] - c1[0]) * f),
        int(c1[1] + (c2[1] - c1[1]) * f),
        int(c1[2] + (c2[2] - c1[2]) * f),
    )


@dataclass(frozen=True)
class GateSideSpec:
    """片手ぶんのゲート定義（正規化座標 x, y と幅 width）。"""

    x: float
    y: float
    width: float


@dataclass(frozen=True)
class GateSpec:
    """1タイミングぶんのゲート定義（片手のみの場合は反対側が None）。"""

    index: int
    time_sec: float
    left: GateSideSpec | None
    right: GateSideSpec | None


@dataclass(frozen=True)
class TunnelWaypoint:
    """トンネル経路上の1中継点（進捗率 t と正規化座標 x, y）。"""

    t: float
    x: float
    y: float


@dataclass(frozen=True)
class TunnelSpec:
    """連続追従トンネルの仕様定義と経路上サンプリング機能。"""

    index: int
    start_time: float
    end_time: float
    side: HandSide
    width: float
    path: list[TunnelWaypoint]
    _waypoint_ts: tuple[float, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_waypoint_ts", tuple(wp.t for wp in self.path))

    def sample(self, u: float) -> tuple[float, float]:
        """トンネル経路上の中心座標 (x, y) を補間して返す（二分探索 O(log M)）。

        Args:
            u: トンネル始点 (0.0) から終点 (1.0) までの進捗率。
        """
        u = clamp(u, 0.0, 1.0)
        pts = self.path
        if len(pts) == 1:
            return pts[0].x, pts[0].y

        # 二分探索で u を含む区間インデックスを O(log M) で特定
        seg_idx = min(max(0, bisect_right(self._waypoint_ts, u) - 1), len(pts) - 2)
        p1, p2 = pts[seg_idx], pts[seg_idx + 1]
        span = max(1e-6, p2.t - p1.t)
        local_t = clamp((u - p1.t) / span, 0.0, 1.0)

        if len(pts) == 2:
            return (p1.x + (p2.x - p1.x) * local_t, p1.y + (p2.y - p1.y) * local_t)

        p0 = pts[max(0, seg_idx - 1)]
        p3 = pts[min(len(pts) - 1, seg_idx + 2)]
        x = catmull_rom(p0.x, p1.x, p2.x, p3.x, local_t)
        y = catmull_rom(p0.y, p1.y, p2.y, p3.y, local_t)
        return clamp(x, 0.0, 1.0), clamp(y, 0.0, 1.0)

    def sample_at_time(self, time_sec: float) -> tuple[float, float]:
        """指定したステージ経過時刻におけるトンネル中心座標 (x, y) を返す。

        Args:
            time_sec: ステージ開始からの経過秒数。
        """
        duration = max(1e-6, self.end_time - self.start_time)
        return self.sample((time_sec - self.start_time) / duration)


@dataclass(frozen=True)
class StageMetadata:
    """メニューカード表示・並び替えに使うステージ概要メタデータ。"""

    stage_id: str
    title: str
    subtitle: str
    order: int
    accent_color: tuple[int, int, int]
    difficulty_level: int = 0
    gate_count: int = 0
    tunnel_count: int = 0
    duration_sec: float = 0.0
    path: Path | None = None


@dataclass(frozen=True)
class StageData:
    """プレイ実行に必要なステージの全譜面データとタイミング設定。"""

    stage_id: str
    duration_sec: float
    lead_time_sec: float
    gates: list[GateSpec]
    tunnels: list[TunnelSpec]
    title: str = ""
    order: int = 100
    accent_color: tuple[int, int, int] = COLOR_LEFT_CYAN
    difficulty_level: int = 0
    lead_in_sec: float = 0.0

    def __post_init__(self) -> None:
        if not self.title:
            object.__setattr__(
                self, "title", self.stage_id.replace("_", " ").replace("-", " ").upper()
            )


@dataclass
class FingerState:
    """片手の人差し指トラッキング状態（正規化座標・有効フラグ・検出状態）。"""

    x: float
    y: float
    active: bool
    detected: bool


@dataclass(frozen=True)
class HandDebugInfo:
    """F3 デバッグ表示用に保持する片手ぶんの MediaPipe 認識詳細データ。"""

    side: HandSide
    raw_label: str
    landmarks: tuple[tuple[float, float], ...]
    active: bool
    raw_tip: tuple[float, float]
    smoothed_tip: tuple[float, float]


@dataclass
class GateSideRuntime:
    """片手ぶんのゲート実行時状態（判定結果・最小正規化距離・確定時刻）。"""

    judge: JudgeKind = "pending"
    best_norm_dist: float = float("inf")
    judged_at: float | None = None


@dataclass
class GateRuntime:
    """1ゲートの実行時状態（左右それぞれの GateSideRuntime を保持）。"""

    spec: GateSpec
    left: GateSideRuntime | None = None
    right: GateSideRuntime | None = None

    def __post_init__(self) -> None:
        if self.spec.left is not None and self.left is None:
            self.left = GateSideRuntime()
        if self.spec.right is not None and self.right is None:
            self.right = GateSideRuntime()


@dataclass
class TunnelRuntime:
    """連続追従トンネルの実行時状態（進入・外縁接触・離脱時間の累積）。"""

    spec: TunnelSpec
    judge: JudgeKind = "pending"
    live_zone: TunnelLiveZone = "idle"
    entered: bool = False
    touched_edge: bool = False
    had_brief_exit: bool = False
    outside_streak: float = 0.0
    total_outside: float = 0.0
    last_eval_elapsed: float | None = None
    judged_at: float | None = None


@dataclass
class RippleEffect:
    """判定確定時に中心から広がるリング波紋エフェクトの状態。"""

    x: float
    y: float
    color: tuple[int, int, int]
    start_time: float
    duration: float
    max_radius: float
    blink: bool = False


@dataclass
class ParticleEffect:
    """判定確定時に飛散するパーティクル（光粒・破片）の状態。"""

    x: float
    y: float
    vx: float
    vy: float
    color: tuple[int, int, int]
    start_time: float
    duration: float
    size: float
    shard: bool = False


@dataclass(frozen=True)
class UIButtonSpec:
    """メニュー・プレイ中・リザルト画面に配置するインタラクティブボタン定義。"""

    button_id: str
    label: str
    rect: tuple[float, float, float, float]
    accent: tuple[int, int, int] = COLOR_WHITE
    subtitle: str = ""
    selected: bool = False
    difficulty_level: int = 0
