"""A test wallet that signs AP2 Checkout Mandates. It stands in for a buyer's real wallet.

The demo trusts this wallet's key only in demo mode, and the UI names it as a test wallet.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from packages.ledger.canonical import b64url_encode, sha256
from packages.protocols.ap2 import VCT, public_jwk

MANDATE_LIFETIME = timedelta(minutes=15)


@dataclass(frozen=True)
class DemoWallet:
    key: ec.EllipticCurvePrivateKey = field(
        default_factory=lambda: ec.generate_private_key(ec.SECP256R1())
    )

    @property
    def public(self) -> dict[str, str]:
        return public_jwk(self.key)

    def sign(self, checkout_jwt: str, *, audience: str, now: datetime) -> str:
        """Approve exactly the checkout the merchant signed."""
        expires = int((now + MANDATE_LIFETIME).timestamp())
        mandate = {
            "vct": VCT,
            "checkout_jwt": checkout_jwt,
            "checkout_hash": b64url_encode(sha256(checkout_jwt.encode())),
            "exp": expires,
        }
        token = jwt.encode(
            {
                "aud": audience,
                "iat": int(now.timestamp()),
                "exp": expires,
                "delegate_payload": [mandate],
            },
            self.key,
            algorithm="ES256",
            headers={"kid": self.public["kid"]},
        )
        return f"{token}~"
