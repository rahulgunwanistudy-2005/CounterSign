"""Ed25519 signing keys. Every signature is bound to a purpose string."""

from dataclasses import dataclass
from enum import StrEnum

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from packages.ledger.canonical import b64url_decode, b64url_encode, sha256_hex


class Purpose(StrEnum):
    """Domain separation: a signature for one purpose never verifies for another."""

    ENTRY = "countersign.entry.v1"
    CHECKPOINT = "countersign.checkpoint.v1"
    RECEIPT = "countersign.receipt.v1"


def _message(purpose: Purpose, body: bytes) -> bytes:
    return purpose.value.encode("ascii") + b"\x00" + body


@dataclass(frozen=True, slots=True)
class PublicKey:
    raw: bytes

    @property
    def key_id(self) -> str:
        return f"ed25519-{sha256_hex(self.raw)[:16]}"

    def verify(self, purpose: Purpose, body: bytes, signature: str) -> bool:
        try:
            Ed25519PublicKey.from_public_bytes(self.raw).verify(
                b64url_decode(signature), _message(purpose, body)
            )
        except (InvalidSignature, ValueError):
            return False
        return True

    def to_jwk(self) -> dict[str, str]:
        return {
            "kty": "OKP",
            "crv": "Ed25519",
            "alg": "EdDSA",
            "use": "sig",
            "kid": self.key_id,
            "x": b64url_encode(self.raw),
        }

    @classmethod
    def from_jwk(cls, jwk: dict[str, str]) -> "PublicKey":
        if jwk.get("kty") != "OKP" or jwk.get("crv") != "Ed25519":
            raise ValueError("expected an Ed25519 JWK")
        return cls(b64url_decode(jwk["x"]))


class SigningKey:
    def __init__(self, seed: bytes) -> None:
        self._private = Ed25519PrivateKey.from_private_bytes(seed)
        self.public = PublicKey(self._private.public_key().public_bytes_raw())

    @property
    def key_id(self) -> str:
        return self.public.key_id

    def sign(self, purpose: Purpose, body: bytes) -> str:
        return b64url_encode(self._private.sign(_message(purpose, body)))


class KeyRing:
    """Current and retired public keys, looked up by key id."""

    def __init__(self, keys: list[PublicKey]) -> None:
        self._by_id = {key.key_id: key for key in keys}

    def verify(self, key_id: str, purpose: Purpose, body: bytes, signature: str) -> bool:
        key = self._by_id.get(key_id)
        return key is not None and key.verify(purpose, body, signature)

    def to_jwks(self) -> dict[str, list[dict[str, str]]]:
        return {"keys": [key.to_jwk() for key in self._by_id.values()]}

    @classmethod
    def from_jwks(cls, document: dict[str, list[dict[str, str]]]) -> "KeyRing":
        return cls([PublicKey.from_jwk(jwk) for jwk in document["keys"]])
