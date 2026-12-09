"""LAN カメラブリッジ用の自己署名 TLS 証明書を自動生成・キャッシュするモジュール。"""

from __future__ import annotations

import datetime
import ipaddress
from pathlib import Path
from typing import Iterable

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def _normalize_ip_addresses(extra_ips: Iterable[str]) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """証明書 SAN に埋め込む IP アドレス集合を重複排除して返す。"""
    parsed: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [
        ipaddress.ip_address("127.0.0.1"),
        ipaddress.ip_address("::1"),
    ]
    seen = set(parsed)
    for raw in extra_ips:
        try:
            addr = ipaddress.ip_address(raw.strip())
        except ValueError:
            continue
        if addr not in seen:
            seen.add(addr)
            parsed.append(addr)
    return parsed


def _is_existing_cert_reusable(
    cert_path: Path,
    key_path: Path,
    required_ips: list[ipaddress.IPv4Address | ipaddress.IPv6Address],
    min_remaining_days: int = 7,
) -> bool:
    """既存の証明書ファイルが有効期限内かつ必要な全 IP SAN を含んでいれば True を返す。"""
    if not (cert_path.is_file() and key_path.is_file()):
        return False
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        now = datetime.datetime.now(datetime.timezone.utc)
        if cert.not_valid_before_utc > now:
            return False
        if cert.not_valid_after_utc <= now + datetime.timedelta(days=min_remaining_days):
            return False
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        cert_ips = set(san.get_values_for_type(x509.IPAddress))
        cert_dns = set(san.get_values_for_type(x509.DNSName))
        if "localhost" not in cert_dns:
            return False
        return all(ip in cert_ips for ip in required_ips)
    except Exception:
        return False


def ensure_self_signed_cert(
    cert_dir: Path,
    extra_ips: Iterable[str] = (),
    validity_days: int = 365,
) -> tuple[Path, Path]:
    """ローカル LAN IP と localhost を SAN に含む自己署名証明書を用意してパスを返す。

    既存証明書が有効かつ全 IP を網羅していれば再利用し、不足または期限間近なら再生成する。

    Args:
        cert_dir: 証明書 (`bridge_cert.pem`) と秘密鍵 (`bridge_key.pem`) の保存先ディレクトリ。
        extra_ips: SAN に追加するローカル LAN IP アドレス一覧。
        validity_days: 新規生成時の有効日数（モダンブラウザ互換のため最大 365 日）。
    """
    cert_dir.mkdir(parents=True, exist_ok=True)
    cert_path = cert_dir / "bridge_cert.pem"
    key_path = cert_dir / "bridge_key.pem"
    required_ips = _normalize_ip_addresses(extra_ips)

    if _is_existing_cert_reusable(cert_path, key_path, required_ips):
        return cert_path, key_path

    private_key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime.now(datetime.timezone.utc)
    clamped_days = max(1, min(int(validity_days), 365))

    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "Untitled26Dec Local Camera Bridge"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Untitled26Dec"),
        ]
    )

    san_entries: list[x509.GeneralName] = [x509.DNSName("localhost")]
    san_entries.extend(x509.IPAddress(ip) for ip in required_ips)

    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(minutes=5))
        .not_valid_after(now + datetime.timedelta(days=clamped_days))
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
        )
        .sign(private_key=private_key, algorithm=hashes.SHA256())
    )

    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    cert_path.write_bytes(cert_pem)
    key_path.write_bytes(key_pem)
    return cert_path, key_path
