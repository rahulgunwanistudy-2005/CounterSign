"""Every way a buyer's mandate can be wrong must stop the sale."""

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from packages.ledger.canonical import b64url_encode, canonicalize, sha256
from packages.protocols import ap2

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
ISSUER = "https://api.test"
CART_HASH = "ab" * 32
MERCHANT = ec.generate_private_key(ec.SECP256R1())
WALLET = ec.generate_private_key(ec.SECP256R1())
TRUSTED = [ap2.public_jwk(WALLET)]
EXPIRY = int((NOW + timedelta(minutes=10)).timestamp())


def checkout_jwt(**changes: Any) -> str:
    key = changes.pop("key", MERCHANT)
    values = {"issuer": ISSUER, "cart": {}, "cart_hash": CART_HASH, "now": NOW}
    return ap2.sign_checkout(key, **(values | changes))


def content(signed: str) -> dict[str, Any]:
    return {
        "vct": ap2.VCT,
        "checkout_jwt": signed,
        "checkout_hash": b64url_encode(sha256(signed.encode())),
        "exp": EXPIRY,
    }


def disclose(*parts: Any) -> str:
    return b64url_encode(canonicalize(list(parts)))


def digest(disclosure: str) -> str:
    return b64url_encode(sha256(disclosure.encode()))


def seal(claims: dict[str, Any], *disclosures: str, key: Any = WALLET) -> str:
    token = jwt.encode(claims, key, "ES256", headers={"kid": ap2.public_jwk(key)["kid"]})
    return "~".join([token, *disclosures, ""])


def claims(delegate: Any, **changes: Any) -> dict[str, Any]:
    return {
        "aud": ISSUER,
        "iat": int(NOW.timestamp()),
        "delegate_payload": [delegate],
        **changes,
    }


def mandate(changes: dict[str, Any] | None = None, **outer: Any) -> str:
    return seal(claims(content(checkout_jwt()) | (changes or {}), **outer))


def verify(text: str) -> ap2.VerifiedMandate:
    return ap2.verify_mandate(
        text,
        merchant_key=MERCHANT,
        issuer=ISSUER,
        trusted_issuers=TRUSTED,
        cart_hash=CART_HASH,
        now=NOW,
    )


def test_a_plain_mandate_is_accepted() -> None:
    verified = verify(mandate())
    assert verified.issuer_kid == TRUSTED[0]["kid"]
    assert verified.expires_at == EXPIRY


def test_a_mandate_with_nested_disclosures_is_accepted() -> None:
    body = content(checkout_jwt())
    hidden = disclose("salt", "checkout_jwt", body.pop("checkout_jwt"))
    outer = disclose("salt", body | {"_sd": [digest(hidden)]})
    verify(seal(claims({"...": digest(outer)}), hidden, outer))


OTHER_KEY = ec.generate_private_key(ec.SECP256R1())
STALE = checkout_jwt(now=NOW - timedelta(hours=2))
OTHER_CART = checkout_jwt(cart_hash="cd" * 32)
FORGED = checkout_jwt(key=OTHER_KEY)
EXTRA = disclose("salt", "unused", 1)


@pytest.mark.parametrize(
    ("text", "code", "why"),
    [
        (mandate() + "~", "unresolved_constraint", "open mandate chains"),
        ("not a token", "invalid_credential", "signature is not valid"),
        (seal(claims({}), key=OTHER_KEY), "invalid_credential", "not trusted"),
        (mandate(_sd_alg="sha-1"), "invalid_credential", "only sha-256"),
        (mandate() + "!!~", "invalid_credential", "disclosure is not valid"),
        (mandate() + disclose("a")[:-1] + "~", "invalid_credential", "disclosure is not valid"),
        (mandate() + b64url_encode(b'{"a":1}') + "~", "invalid_credential", "not valid"),
        (mandate() + EXTRA + "~", "invalid_credential", "unreferenced disclosure"),
        (mandate(delegate_payload=[]), "invalid_mandate", "expected one delegate"),
        (mandate(delegate_payload=[{}, {}]), "invalid_mandate", "expected one delegate"),
        (mandate(delegate_payload=["text"]), "invalid_mandate", "not an object"),
        (seal(claims({"...": "missing"})), "invalid_mandate", "was not disclosed"),
        (
            seal(claims({"_sd": [digest(EXTRA)], "unused": 2}), EXTRA),
            "invalid_credential",
            "disclosure is not valid",
        ),
        (mandate({"vct": "mandate.payment.1"}), "invalid_mandate", "expected mandate.checkout.1"),
        (mandate({"exp": EXPIRY - 3600}), "invalid_mandate", "expired"),
        (mandate({"exp": 0}), "invalid_mandate", "no expiry"),
        (mandate(iat=EXPIRY), "invalid_mandate", "issued in the future"),
        (mandate(aud="https://other.test"), "invalid_mandate", "another merchant"),
        (mandate({"checkout_jwt": None}), "invalid_mandate", "was not disclosed"),
        (mandate({"checkout_hash": "x"}), "invalid_mandate", "does not match"),
        (mandate(content(FORGED)), "invalid_mandate", "not signed by us"),
        (mandate(content(STALE)), "invalid_mandate", "has expired"),
        (mandate(content(OTHER_CART)), "invalid_mandate", "different cart"),
        (mandate({"exp": "soon"}), "invalid_mandate", "not a time"),
    ],
)
def test_a_wrong_mandate_is_refused(text: str, code: str, why: str) -> None:
    with pytest.raises(ap2.MandateRejected, match=why) as caught:
        verify(text)
    assert caught.value.code == code
