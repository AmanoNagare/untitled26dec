"""ドメイン層および描画層で共通利用する補間・色合成・当たり判定距離ユーティリティ。"""

from __future__ import annotations


def clamp(value: float, low: float, high: float) -> float:
    """数値を指定区間内に制限して返す。"""
    return max(low, min(high, value))


def catmull_rom(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    """4制御点から Catmull-Rom スプライン補間値を計算する。"""
    t2 = t * t
    t3 = t2 * t
    c1 = 2.0 * p1
    c2 = (-p0 + p2) * t
    c3 = (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
    c4 = (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    return 0.5 * (c1 + c2 + c3 + c4)


def blend_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    """2つの RGB 色を指定比率で線形合成する。"""
    f = clamp(factor, 0.0, 1.0)
    r = int(c1[0] + (c2[0] - c1[0]) * f)
    g = int(c1[1] + (c2[1] - c1[1]) * f)
    b = int(c1[2] + (c2[2] - c1[2]) * f)
    return (r, g, b)


def compute_radii_for_width(width: float, vertical_ratio: float = 1.25) -> tuple[float, float]:
    """当たり判定と描画枠で共通利用する正規化半幅・半高 (rx, ry) を算出する。"""
    rx = max(width * 0.5, 1e-4)
    ry = max(width * 0.5 * vertical_ratio, 1e-4)
    return rx, ry


def compute_rect_norm_dist(x: float, y: float, cx: float, cy: float, rx: float, ry: float) -> float:
    """矩形ゲート／トンネル枠と 1:1 一致するチェビシェフ（L∞）正規化距離を返す。"""
    return max(abs(x - cx) / rx, abs(y - cy) / ry)
