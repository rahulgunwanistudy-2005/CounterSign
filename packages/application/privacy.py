"""Turn personal data into values safe to keep in an append-only ledger."""

import hmac
import ipaddress
from hashlib import sha256

from packages.settings import Settings


def email_hash(settings: Settings, email: str) -> str:
    return _keyed(settings, email.strip().lower())


def client_hash(settings: Settings, user_agent: str) -> str:
    return _keyed(settings, user_agent)[:32]


def coarse_network(address: str | None) -> str:
    """Keep /24 for IPv4 and /48 for IPv6. The full address is never stored."""
    try:
        ip = ipaddress.ip_address(address or "")
    except ValueError:
        return "unknown"
    return str(ipaddress.ip_network(f"{ip}/{24 if ip.version == 4 else 48}", strict=False))


def mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}"


def _keyed(settings: Settings, text: str) -> str:
    return hmac.new(settings.email_pepper, text.encode(), sha256).hexdigest()
