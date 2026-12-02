"""Short signed tokens. Each kind opens exactly one door."""

import hmac
import json
from datetime import datetime, timedelta
from enum import StrEnum
from hashlib import sha256

from packages.ledger.canonical import b64url_decode, b64url_encode
from packages.settings import Settings


class TokenKind(StrEnum):
    # Given to the buyer's agent: read the order, ask for a refund.
    ORDER = "order"
    # Sent only to the buyer's inbox: confirm consent, get the file.
    BUYER = "buyer"
    # One file, ten minutes.
    DOWNLOAD = "download"
    # A demo puzzle the browser solves before it may start a run.
    PUZZLE = "puzzle"


LIFETIME = {
    TokenKind.ORDER: timedelta(days=60),
    TokenKind.BUYER: timedelta(days=60),
    TokenKind.DOWNLOAD: timedelta(minutes=10),
    TokenKind.PUZZLE: timedelta(minutes=5),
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
    found_kind, subject, expires = json.loads(b64url_decode(body))
    if found_kind != kind or expires < now.timestamp():
        return None
    return str(subject)


def _sign(settings: Settings, body: str) -> str:
    return b64url_encode(hmac.new(settings.token_secret, body.encode(), sha256).digest())
