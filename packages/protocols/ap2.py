"""AP2 v0.2 Checkout Mandates, direct (human present) mode.

We sign each checkout as a JWT. The buyer's trusted surface returns a closed Checkout Mandate:
an ES256 SD-JWT whose delegate payload discloses our checkout JWT and its hash. Verification
binds the mandate to one session and one cart. Chains that carry open mandates are refused
with `unresolved_constraint`, as the specification allows for verifiers that cannot evaluate
constraints.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from packages.ledger.canonical import b64url_decode, b64url_encode, sha256

VCT = "mandate.checkout.1"
CHECKOUT_LIFETIME = timedelta(hours=1)
_CLOCK_SKEW = 60


class MandateRejected(Exception):
    def __init__(self, code: str, description: str) -> None:
        super().__init__(description)
        self.code = code
        self.description = description


@dataclass(frozen=True, slots=True)
class VerifiedMandate:
    issuer_kid: str
    reference: str
    checkout_hash: str
    expires_at: int


def public_jwk(key: ec.EllipticCurvePrivateKey) -> dict[str, str]:
    numbers = key.public_key().public_numbers()
    jwk = {
        "kty": "EC",
        "crv": "P-256",
        "x": b64url_encode(numbers.x.to_bytes(32)),
        "y": b64url_encode(numbers.y.to_bytes(32)),
    }
    # RFC 7638 thumbprint: required members in lexical order.
    thumbprint = sha256(json.dumps(jwk, sort_keys=True, separators=(",", ":")).encode())
    return {**jwk, "kid": b64url_encode(thumbprint), "alg": "ES256", "use": "sig"}


def sign_checkout(
    key: ec.EllipticCurvePrivateKey,
    *,
    issuer: str,
    cart: dict[str, Any],
    cart_hash: str,
    now: datetime,
) -> str:
    return jwt.encode(
        {
            "iss": issuer,
            "iat": int(now.timestamp()),
            "exp": int((now + CHECKOUT_LIFETIME).timestamp()),
            "checkout": cart,
            "cart_hash": cart_hash,
        },
        key,
        algorithm="ES256",
        headers={"kid": public_jwk(key)["kid"]},
    )


def verify_mandate(
    mandate: str,
    *,
    merchant_key: ec.EllipticCurvePrivateKey,
    issuer: str,
    trusted_issuers: Sequence[dict[str, str]],
    cart_hash: str,
    now: datetime,
) -> VerifiedMandate:
    if "~~" in mandate:
        raise MandateRejected("unresolved_constraint", "open mandate chains are not supported")
    token, *disclosures = mandate.split("~")
    claims, kid = _verify_signature(token, trusted_issuers)
    content = _resolve(claims, [item for item in disclosures if item])

    if content.get("vct") != VCT:
        raise MandateRejected("invalid_mandate", f"expected {VCT}")
    _check_times(claims, content, now)
    if claims.get("aud") != issuer:
        raise MandateRejected("invalid_mandate", "mandate is addressed to another merchant")

    checkout_jwt = content.get("checkout_jwt")
    if not isinstance(checkout_jwt, str):
        raise MandateRejected("invalid_mandate", "checkout_jwt was not disclosed")
    checkout_hash = b64url_encode(sha256(checkout_jwt.encode("ascii", "replace")))
    if content.get("checkout_hash") != checkout_hash:
        raise MandateRejected("invalid_mandate", "checkout_hash does not match checkout_jwt")
    try:
        # The expiry that matters is checked below against the injected clock.
        checkout = jwt.decode(
            checkout_jwt,
            merchant_key.public_key(),
            algorithms=["ES256"],
            issuer=issuer,
            options={"verify_exp": False, "verify_iat": False},
        )
    except jwt.PyJWTError as exc:
        raise MandateRejected("invalid_mandate", "checkout_jwt was not signed by us") from exc
    if checkout["exp"] < now.timestamp():
        raise MandateRejected("invalid_mandate", "the signed checkout has expired")
    if checkout["cart_hash"] != cart_hash:
        raise MandateRejected("invalid_mandate", "mandate covers a different cart")
    return VerifiedMandate(
        issuer_kid=kid,
        reference=b64url_encode(sha256(mandate.encode("ascii"))),
        checkout_hash=checkout_hash,
        expires_at=min(int(checkout["exp"]), int(_expiry(claims, content))),
    )


def checkout_receipt(
    key: ec.EllipticCurvePrivateKey,
    *,
    issuer: str,
    reference: str,
    order_id: str | None,
    error: MandateRejected | None,
    now: datetime,
) -> str:
    body: dict[str, Any] = {"iss": issuer, "iat": int(now.timestamp()), "reference": reference}
    if error is None:
        body |= {"status": "Success", "order_id": order_id}
    else:
        body |= {"status": "Error", "error": error.code, "error_description": error.description}
    return jwt.encode(body, key, algorithm="ES256", headers={"kid": public_jwk(key)["kid"]})


def _verify_signature(token: str, trusted: Sequence[dict[str, str]]) -> tuple[dict[str, Any], str]:
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        jwk = next((item for item in trusted if item.get("kid") == kid), None)
        if jwk is None:
            raise MandateRejected("invalid_credential", "mandate signer is not trusted")
        claims = jwt.decode(
            token,
            jwt.PyJWK.from_dict(dict(jwk), algorithm="ES256").key,
            algorithms=["ES256"],
            options={"verify_exp": False, "verify_iat": False, "verify_aud": False},
        )
    except jwt.PyJWTError as exc:
        raise MandateRejected("invalid_credential", "mandate signature is not valid") from exc
    return claims, str(kid)


def _resolve(claims: dict[str, Any], disclosures: Sequence[str]) -> dict[str, Any]:
    """Open the one delegate payload. Every disclosure must be used exactly once."""
    if claims.get("_sd_alg", "sha-256") != "sha-256":
        raise MandateRejected("invalid_credential", "only sha-256 disclosures are supported")
    by_digest: dict[str, list[Any]] = {}
    for item in disclosures:
        try:
            decoded = json.loads(b64url_decode(item))
        except ValueError as exc:
            raise MandateRejected("invalid_credential", "disclosure is not valid") from exc
        if not isinstance(decoded, list):
            raise MandateRejected("invalid_credential", "disclosure is not valid")
        by_digest[b64url_encode(sha256(item.encode("ascii")))] = decoded

    delegates = claims.get("delegate_payload")
    if not isinstance(delegates, list) or len(delegates) != 1:
        raise MandateRejected("invalid_mandate", "expected one delegate payload")
    element = delegates[0]
    if isinstance(element, dict) and set(element) == {"..."}:
        disclosed = by_digest.pop(element["..."], None)
        if disclosed is None or len(disclosed) != 2:
            raise MandateRejected("invalid_mandate", "delegate payload was not disclosed")
        element = disclosed[1]
    if not isinstance(element, dict):
        raise MandateRejected("invalid_mandate", "delegate payload is not an object")

    content = {name: value for name, value in element.items() if name != "_sd"}
    for digest in element.get("_sd", []):
        disclosed = by_digest.pop(digest, None)
        if disclosed is not None:
            if len(disclosed) != 3 or disclosed[1] in content:
                raise MandateRejected("invalid_credential", "disclosure is not valid")
            content[disclosed[1]] = disclosed[2]
    if by_digest:
        raise MandateRejected("invalid_credential", "mandate has an unreferenced disclosure")
    return content


def _expiry(claims: dict[str, Any], content: dict[str, Any]) -> float:
    return _moment(content.get("exp", claims.get("exp", 0)))


def _moment(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise MandateRejected("invalid_mandate", "mandate time is not a time")
    return float(value)


def _check_times(claims: dict[str, Any], content: dict[str, Any], now: datetime) -> None:
    moment = now.timestamp()
    if _expiry(claims, content) < moment:
        raise MandateRejected("invalid_mandate", "mandate has expired or has no expiry")
    if _moment(claims.get("iat", 0)) > moment + _CLOCK_SKEW:
        raise MandateRejected("invalid_mandate", "mandate was issued in the future")
