"""カメラブリッジのトンネル起動およびターミナル案内バナー出力ヘルパー。"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from untitled26dec.infrastructure.bridge.bridge_log import _append_token_query, emit_log
from untitled26dec.infrastructure.bridge.bridge_server import CameraBridgeHTTPServer
from untitled26dec.infrastructure.bridge.cloudflare_tunnel import CloudflareQuickTunnel
from untitled26dec.infrastructure.bridge.localhost_run_tunnel import LocalhostRunTunnel
from untitled26dec.infrastructure.bridge.tunnel_discovery import find_cloudflared_binary
from untitled26dec.infrastructure.terminal_qr import render_terminal_qr


def start_requested_tunnel(args: argparse.Namespace, actual_port: int, access_token: str | None, verbose_logs: bool) -> tuple[CloudflareQuickTunnel | LocalhostRunTunnel | None, str | None, bool]:
    """--tunnel 指定時に localhost.run / Cloudflare トンネルを起動する（失敗時は ok=False）。"""
    if not args.tunnel: return None, None, True
    if args.cert is not None:
        print("[Warning] --tunnel requires HTTP on the primary port; omit --cert when using --tunnel.")
        return None, None, True

    provider = args.tunnel_provider
    raw_url: str | None = None
    last_err: Exception | None = None
    tunnel: CloudflareQuickTunnel | LocalhostRunTunnel | None = None

    if provider in ("auto", "localhost.run"):
        ssh_bin = shutil.which("ssh")
        if ssh_bin is not None:
            print("Starting localhost.run SSH Tunnel (instant wildcard HTTPS *.lhr.life)...")
            lhr = LocalhostRunTunnel(Path(ssh_bin), verbose_logs)
            try:
                raw_url, tunnel = lhr.start(actual_port), lhr
            except Exception as exc:
                last_err = exc
                if provider == "auto": emit_log("TUNNEL", "localhost.run SSH tunnel unavailable; falling back to Cloudflare Quick Tunnel...")
        elif provider == "localhost.run": last_err = RuntimeError("OpenSSH 'ssh' executable was not found in PATH.")

    if raw_url is None and provider in ("auto", "cloudflare"):
        binary = find_cloudflared_binary(args.cloudflared)
        if binary is not None:
            print("Starting Cloudflare Quick Tunnel (trusted HTTPS for Firefox / DuckDuckGo / Safari)...")
            cf = CloudflareQuickTunnel(binary, verbose_logs)
            try:
                raw_url, tunnel = cf.start(f"http://127.0.0.1:{actual_port}"), cf
            except Exception as exc:
                last_err = exc
        elif provider == "cloudflare":
            print("[Error] cloudflared was not found.\n  Run no_camera_tunnel.bat / .ps1 to auto-download it, or pass --cloudflared <path>.")
            return None, None, False

    if raw_url is None:
        print(f"[Error] {last_err or 'Failed to start HTTPS tunnel.'}")
        return None, None, False
    return tunnel, _append_token_query(raw_url, access_token), True


def print_startup_banner(args: argparse.Namespace, primary_scheme: str, actual_port: int, https_server: CameraBridgeHTTPServer | None, tunnel_url: str | None, local_ips: list[str], access_token: str | None) -> None:
    """接続 URL・QR コード・操作案内をターミナルへ整形出力する。"""
    print("=" * 60 + "\n  Untitled26Dec Camera Bridge Server\n" + "=" * 60)
    print(f"  Local URL (PC)    : {primary_scheme}://localhost:{actual_port}")
    if tunnel_url: print("  " + "-" * 58 + f"\n  Trusted HTTPS Tunnel (Firefox / DuckDuckGo / Safari / Chrome):\n    {tunnel_url}")
    if https_server is not None:
        hp = https_server.server_address[1]
        print("  " + "-" * 58 + "\n  LAN Auto-HTTPS (Chrome / PC Firefox / Safari — accept cert warning once):")
        for ip in local_ips: print(f"    {_append_token_query(f'https://{ip}:{hp}', access_token)}")
    if local_ips:
        print("  LAN HTTP (Android USB adb reverse / fallback):")
        for ip in local_ips: print(f"    {_append_token_query(f'{primary_scheme}://{ip}:{actual_port}', access_token)}")

    qr_target, qr_label = None, ""
    if tunnel_url: qr_target, qr_label = tunnel_url, "Trusted HTTPS Tunnel (Firefox / DuckDuckGo / Safari / Chrome)"
    elif https_server is not None and local_ips: qr_target, qr_label = _append_token_query(f"https://{local_ips[0]}:{https_server.server_address[1]}", access_token), "LAN Auto-HTTPS"
    elif local_ips: qr_target, qr_label = _append_token_query(f"{primary_scheme}://{local_ips[0]}:{actual_port}", access_token), "LAN HTTP"
    if qr_target and not args.no_qr:
        print(f"\n  Scan QR Code [{qr_label}]:")
        for line in render_terminal_qr(qr_target).splitlines(): print("    " + line)

    print("\n  1) Open the URL / QR code above on your phone browser and tap 'Start Camera'.")
    if not tunnel_url:
        print("     * For Firefox (Android) / DuckDuckGo: use no_camera_tunnel.bat / .ps1 (or --tunnel)")
        print(f"       or Android USB: adb reverse tcp:{actual_port} tcp:{actual_port} -> http://localhost:{actual_port}")
    mode_msg = "Auto-Play ON: tapping 'Start Camera' launches Untitled26Dec; 'Stop' closes it." if args.auto_play else "Press [P] here to launch Untitled26Dec (or run play_no_camera.bat)."
    print(f"  2) {mode_msg}\n     Keyboard shortcuts here: [P] Launch game  |  [S] Stop game  |  [Q] Quit all")
    print("  3) Live connection & phone diagnostic logs will appear below:\n     (If NOTHING appears here when opening the URL on your phone,\n      your phone could not reach this PC — check Windows Firewall / Wi-Fi / Tunnel.)")
    print("  Press [Q] or Ctrl+C to stop.\n" + "=" * 60)
