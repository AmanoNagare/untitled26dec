"""スマホ接続 URL をターミナル上でスキャン可能な QR コード文字列に変換するヘルパー。"""

from __future__ import annotations

import sys

import segno


def _supports_unicode_blocks(encoding: str | None) -> bool:
    """指定エンコーディングが Unicode ハーフブロック文字をエンコード可能か判定する。"""
    enc = encoding or "utf-8"
    try:
        "▀▄█ ".encode(enc)
        return True
    except (LookupError, UnicodeEncodeError):
        return False


def render_terminal_qr(
    url: str,
    border: int = 2,
    encoding: str | None = None,
    invert_for_dark_bg: bool = True,
) -> str:
    """URL からターミナル表示用の QR コード文字列を生成する。

    UTF-8 対応ターミナルでは上下2行を1文字にまとめたコンパクトなハーフブロック表現を出力し、
    従来の cp932 等では文字化けしない ASCII 表現へ自動フォールバックする。

    Args:
        url: QR コード化する URL 文字列。
        border: クワイエットゾーンのモジュール幅。
        encoding: 出力先エンコーディング（省略時は sys.stdout.encoding を自動判定）。
        invert_for_dark_bg: 黒背景ターミナル上でスマホカメラが読み取りやすいよう白黒反転するか。
    """
    qr = segno.make(url, error="l")
    matrix = [list(row) for row in qr.matrix_iter(scale=1, border=border)]
    height = len(matrix)
    width = len(matrix[0]) if height else 0

    target_enc = encoding if encoding is not None else getattr(sys.stdout, "encoding", "utf-8")
    if _supports_unicode_blocks(target_enc):
        # On dark terminals, foreground glyph = light module, space = dark module.
        lines: list[str] = []
        for y in range(0, height, 2):
            row_top = matrix[y]
            row_bot = matrix[y + 1] if (y + 1) < height else [0] * width
            chars: list[str] = []
            for x in range(width):
                top_lit = (row_top[x] == 0) if invert_for_dark_bg else (row_top[x] == 1)
                bot_lit = (row_bot[x] == 0) if invert_for_dark_bg else (row_bot[x] == 1)
                if top_lit and bot_lit:
                    chars.append("█")
                elif top_lit:
                    chars.append("▀")
                elif bot_lit:
                    chars.append("▄")
                else:
                    chars.append(" ")
            lines.append("".join(chars))
        return "\n".join(lines)

    # Legacy codepage fallback (e.g., Windows cp932 without UTF-8 console mode)
    ascii_lines: list[str] = []
    for row in matrix:
        cells = [
            ("##" if ((cell == 0) if invert_for_dark_bg else (cell == 1)) else "  ")
            for cell in row
        ]
        ascii_lines.append("".join(cells))
    return "\n".join(ascii_lines)
