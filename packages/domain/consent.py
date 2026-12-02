"""How strongly a human authorized an order."""

from enum import IntEnum, StrEnum

from packages.ledger.canonical import sha256


class ConsentLevel(IntEnum):
    """Ordered so evidence strength can be compared."""

    NONE = 0
    MEDIUM = 1
    STRONG = 2

    @property
    def label(self) -> str:
        return self.name.lower()


class ConsentMethod(StrEnum):
    PASSKEY = "passkey"
    AP2 = "ap2"
    EMAIL = "email"


LEVEL_BY_METHOD = {
    ConsentMethod.PASSKEY: ConsentLevel.STRONG,
    ConsentMethod.AP2: ConsentLevel.STRONG,
    ConsentMethod.EMAIL: ConsentLevel.MEDIUM,
}

_CHALLENGE_CONTEXT = b"countersign.consent.v1\x00"


def passkey_challenge(cart_hash: str, nonce: bytes) -> bytes:
    """Signing this challenge is signing the cart. The nonce stops replay."""
    if len(nonce) < 16:
        raise ValueError("nonce must be at least 16 bytes")
    return sha256(_CHALLENGE_CONTEXT + bytes.fromhex(cart_hash) + nonce)
