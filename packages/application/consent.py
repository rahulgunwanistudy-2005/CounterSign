"""Record what the human authorized: passkey, AP2 mandate or email confirmation."""

import json
import secrets
from datetime import timedelta
from typing import Any

import webauthn
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn.helpers import parse_authentication_credential_json
from webauthn.helpers.cose import COSEAlgorithmIdentifier
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from packages.application import payouts
from packages.application.app import App
from packages.application.ledger_writer import record
from packages.domain.consent import LEVEL_BY_METHOD, ConsentMethod, passkey_challenge
from packages.domain.entries import EntryKind
from packages.domain.ids import new_id
from packages.ledger.canonical import b64url_decode, b64url_encode, canonicalize, sha256_hex
from packages.storage.models import Consent, ConsentChallenge, Dispute, Order, Passkey
from packages.storage.outbox import enqueue

CHALLENGE_LIFETIME = timedelta(minutes=5)
_ALGORITHMS = [COSEAlgorithmIdentifier.ECDSA_SHA_256]


class ConsentError(Exception):
    pass


async def begin_passkey(app: App, order: Order) -> dict[str, Any]:
    """Ask for a signature if the buyer has a passkey, otherwise ask to create one."""
    async with app.sessions.begin() as db:
        known = list(
            await db.scalars(
                select(Passkey).where(Passkey.buyer_email_hash == order.buyer_email_hash)
            )
        )
        nonce = secrets.token_bytes(32)
        purpose = "sign" if known else "register"
        db.add(
            ConsentChallenge(
                nonce=nonce,
                order_id=order.id,
                purpose=purpose,
                expires_at=app.now() + CHALLENGE_LIFETIME,
            )
        )
    if known:
        options = webauthn.generate_authentication_options(
            rp_id=app.settings.rp_id,
            challenge=passkey_challenge(order.cart_hash, nonce),
            allow_credentials=[
                PublicKeyCredentialDescriptor(id=b64url_decode(key.credential_id)) for key in known
            ],
            user_verification=UserVerificationRequirement.REQUIRED,
        )
        public = json.loads(webauthn.options_to_json(options))
    else:
        registration = webauthn.generate_registration_options(
            rp_id=app.settings.rp_id,
            rp_name="Countersign",
            user_name="Buyer",
            user_display_name="Countersign buyer",
            user_id=secrets.token_bytes(32),
            challenge=nonce,
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.PREFERRED,
                user_verification=UserVerificationRequirement.REQUIRED,
            ),
            supported_pub_key_algs=_ALGORITHMS,
        )
        public = json.loads(webauthn.options_to_json(registration))
    return {"step": purpose, "nonce": b64url_encode(nonce), "options": public}


async def _use_challenge(
    db: AsyncSession, app: App, order: Order, nonce: str, purpose: str
) -> bytes:
    raw = b64url_decode(nonce)
    challenge = await db.scalar(
        select(ConsentChallenge).where(ConsentChallenge.nonce == raw).with_for_update()
    )
    if (
        challenge is None
        or challenge.order_id != order.id
        or challenge.purpose != purpose
        or challenge.used_at is not None
        or challenge.expires_at <= app.now()
    ):
        raise ConsentError("This request expired. Try again.")
    challenge.used_at = app.now()
    return raw


async def register_passkey(app: App, order: Order, nonce: str, credential: dict[str, Any]) -> None:
    async with app.sessions.begin() as db:
        challenge = await _use_challenge(db, app, order, nonce, "register")
        try:
            verified = webauthn.verify_registration_response(
                credential=credential,
                expected_challenge=challenge,
                expected_rp_id=app.settings.rp_id,
                expected_origin=app.settings.web_url,
                require_user_verification=True,
                supported_pub_key_algs=_ALGORITHMS,
            )
        except (webauthn.helpers.exceptions.WebAuthnException, ValueError, KeyError) as exc:
            raise ConsentError("The passkey could not be verified.") from exc
        db.add(
            Passkey(
                credential_id=b64url_encode(verified.credential_id),
                buyer_email_hash=order.buyer_email_hash,
                public_key=verified.credential_public_key,
                sign_count=verified.sign_count,
                created_at=app.now(),
            )
        )


async def confirm_passkey(app: App, order: Order, nonce: str, credential: dict[str, Any]) -> None:
    async with app.sessions.begin() as db:
        raw_nonce = await _use_challenge(db, app, order, nonce, "sign")
        try:
            parsed = parse_authentication_credential_json(credential)
            passkey = await db.get(Passkey, b64url_encode(parsed.raw_id), with_for_update=True)
            if passkey is None or passkey.buyer_email_hash != order.buyer_email_hash:
                raise ConsentError("This passkey does not belong to the buyer.")
            verified = webauthn.verify_authentication_response(
                credential=parsed,
                expected_challenge=passkey_challenge(order.cart_hash, raw_nonce),
                expected_rp_id=app.settings.rp_id,
                expected_origin=app.settings.web_url,
                credential_public_key=passkey.public_key,
                credential_current_sign_count=passkey.sign_count,
                require_user_verification=True,
            )
        except (webauthn.helpers.exceptions.WebAuthnException, ValueError, KeyError) as exc:
            raise ConsentError("The passkey signature could not be verified.") from exc
        passkey.sign_count = verified.new_sign_count
        response = parsed.response
        await _record(
            db,
            app,
            order,
            ConsentMethod.PASSKEY,
            {
                "credential_id": passkey.credential_id,
                "public_key": _p256_jwk(passkey.public_key),
                "client_data": b64url_encode(response.client_data_json),
                "authenticator_data": b64url_encode(response.authenticator_data),
                "signature": b64url_encode(response.signature),
                "nonce": nonce,
                "cart_hash": order.cart_hash,
                "rp_id": app.settings.rp_id,
                "origin": app.settings.web_url,
            },
        )


async def confirm_email(app: App, order: Order) -> None:
    async with app.sessions.begin() as db:
        await _record(
            db,
            app,
            order,
            ConsentMethod.EMAIL,
            {
                "cart_hash": order.cart_hash,
                "buyer": order.buyer_email_hash,
                "statement": "I bought this",
                "at": app.now().isoformat(),
            },
        )


async def record_ap2(db: AsyncSession, app: App, order: Order, proof: dict[str, Any]) -> None:
    await _record(db, app, order, ConsentMethod.AP2, {**proof, "cart_hash": order.cart_hash})


async def _record(
    db: AsyncSession, app: App, order: Order, method: ConsentMethod, proof: dict[str, Any]
) -> None:
    locked = await payouts.lock_order(db, order.id)
    if locked is None or locked.paid_at is None:
        raise ConsentError("This order is not paid.")
    if await _has_dispute(db, order.id):
        # Consent collected after the bank asked would prove nothing.
        raise ConsentError("This purchase is already disputed.")
    level = LEVEL_BY_METHOD[method]
    inserted = await db.scalar(
        insert(Consent)
        .values(
            id=new_id("con"),
            order_id=order.id,
            level=int(level),
            method=method.value,
            proof=proof,
            verified_at=app.now(),
        )
        .on_conflict_do_nothing(index_elements=["order_id", "method"])
        .returning(Consent.id)
    )
    if inserted is None:
        return
    await record(
        db,
        app,
        creator_id=order.creator_id,
        order_id=order.id,
        kind=EntryKind.CONSENT_RECORDED,
        data={
            "level": level.label,
            "method": method.value,
            "cart_hash": order.cart_hash,
            "proof_hash": sha256_hex(canonicalize(proof)),
        },
    )
    await payouts.reassess(db, app, locked)
    await enqueue(
        db,
        "ledger.checkpoint",
        {"creator_id": order.creator_id},
        run_at=app.now(),
        dedupe_key=f"ledger.checkpoint:{order.id}:{method.value}",
    )


async def _has_dispute(db: AsyncSession, order_id: str) -> bool:
    return (
        await db.scalar(select(Dispute.id).where(Dispute.order_id == order_id).limit(1))
    ) is not None


def _p256_jwk(cose_key: bytes) -> dict[str, str]:
    """Browsers check the passkey signature with WebCrypto, which wants a JWK."""
    from webauthn.helpers import decode_credential_public_key
    from webauthn.helpers.decode_credential_public_key import DecodedEC2PublicKey

    key = decode_credential_public_key(cose_key)
    if not isinstance(key, DecodedEC2PublicKey):
        raise ConsentError("Only P-256 passkeys are supported.")
    return {"kty": "EC", "crv": "P-256", "x": b64url_encode(key.x), "y": b64url_encode(key.y)}
