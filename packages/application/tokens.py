"""Short signed tokens. Each kind opens exactly one door."""

import hmac
import json
from datetime import datetime, timedelta
from enum import StrEnum
from hashlib import sha256

from packages.ledger.canonical import b64url_decode, b64url_encode
from packages.settings import Settings


class TokenKind(StrEnum):
    # The buyer's own link: see the order, get the file, report a problem.
    BUYER = "buyer"
    # One file, ten minutes.
    DOWNLOAD = "download"
    # A creator's console, issued by the platform that hosts the store.
    CREATOR = "creator"


LIFETIME = {
    TokenKind.BUYER: timedelta(days=90),
    TokenKind.DOWNLOAD: timedelta(minutes=10),
    TokenKind.CREATOR: timedelta(days=30),
}


def issue(settings: Settings, kind: TokenKind, subject: str, now: datetime) -> str:
    expires = int((now + LIFETIME[kind]).timestamp())
    body = b64url_encode(json.dumps([kind, subject, expires], separators=(",", ":")).encode())
    return f"{body}.{_sign(settings, body)}"


def read(settings: Settings, kind: TokenKind, token: str, now: datetime) -> str | None:
    """Return the subject, or None for anything wrong, expired or meant for another door."""
    body, _, signature = token.partition(".")
    if not hmac.compare_digest(signature.encode(), _sign(settings, body).encode()):
        return None
    try:
        found_kind, subject, expires = json.loads(b64url_decode(body))
    except (ValueError, TypeError):
        return None
    if found_kind != kind or expires < now.timestamp():
        return None
    return str(subject)


def _sign(settings: Settings, body: str) -> str:
    return b64url_encode(hmac.new(settings.token_secret, body.encode(), sha256).digest())
