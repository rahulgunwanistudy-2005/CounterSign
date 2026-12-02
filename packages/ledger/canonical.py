"""Canonical JSON (RFC 8785) and the hashing helpers every other ledger module uses."""

import base64
import hashlib
from collections.abc import Mapping, Sequence

import rfc8785

type JsonValue = str | int | bool | Sequence["JsonValue"] | Mapping[str, "JsonValue"] | None
type JsonObject = Mapping[str, JsonValue]


class NotCanonical(ValueError):
    """The value has no exact canonical form."""


def canonicalize(value: JsonValue) -> bytes:
    """Serialize to RFC 8785 bytes. Floats are refused so money is always an integer."""
    _refuse_floats(value)
    try:
        return rfc8785.dumps(value)
    except rfc8785.CanonicalizationError as exc:
        raise NotCanonical(str(exc)) from exc


def _refuse_floats(value: object) -> None:
    if isinstance(value, float):
        raise NotCanonical("floats are not allowed in ledger payloads")
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise NotCanonical("object keys must be strings")
            _refuse_floats(item)
    elif isinstance(value, Sequence) and not isinstance(value, str | bytes):
        for item in value:
            _refuse_floats(item)


def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
