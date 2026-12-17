"""スマホブラウザ向け WebSocket 高速送信＆診断ログ HTML アセンブラ。"""

from __future__ import annotations

from pathlib import Path

_ASSETS_DIR = Path(__file__).resolve().parent / "mobile_assets"
_TEMPLATE = (_ASSETS_DIR / "template.html").read_text(encoding="utf-8")
_STYLE = (_ASSETS_DIR / "styles.css").read_text(encoding="utf-8")
_SCRIPT_PARTS = (
    (_ASSETS_DIR / "state_and_log.js").read_text(encoding="utf-8"),
    (_ASSETS_DIR / "transport.js").read_text(encoding="utf-8"),
    (_ASSETS_DIR / "camera_loop.js").read_text(encoding="utf-8"),
)
_ASSEMBLED_TEMPLATE = _TEMPLATE.replace("__STYLE__", _STYLE).replace("__SCRIPT__", "\n".join(_SCRIPT_PARTS))


def render_mobile_sender_html(https_port: int | None = None, require_token: bool = False) -> str:
    """起動モード（LAN HTTPS ポート有無・トークン認証有無）を反映した送信ページ HTML を返す。"""
    port_str = str(https_port) if https_port is not None else ""
    token_str = "true" if require_token else "false"
    return _ASSEMBLED_TEMPLATE.replace("__HTTPS_PORT__", port_str).replace("__REQUIRE_TOKEN__", token_str)


MOBILE_SENDER_HTML = render_mobile_sender_html()
