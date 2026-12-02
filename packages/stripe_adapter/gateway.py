"""The only module that talks to Stripe. Every write carries an idempotency key."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from io import BytesIO
from typing import Any, Protocol

import stripe

# Accepting shared payment tokens needs Stripe's public preview version.
SPT_API_VERSION = "2026-09-30.preview"
TIMEOUT_SECONDS = 20
RETRY_DELAYS = (0.25, 1.0)


class StripeTransient(Exception):
    """Rate limit, outage or network trouble. Safe to retry with the same key."""


class StripeRejected(Exception):
    """Stripe understood the request and refused it. Retrying will not help."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


class CardDeclined(StripeRejected):
    pass


@dataclass(frozen=True, slots=True)
class Payment:
    intent_id: str
    charge_id: str
    amount: int
    risk_level: str


@dataclass(frozen=True, slots=True)
class ChargeRequest:
    order_id: str
    amount: int
    currency: str
    payment_token: str
    description: str
    idempotency_key: str


class PaymentGateway(Protocol):
    async def charge(self, request: ChargeRequest) -> Payment: ...
    async def refund(self, charge_id: str, amount: int, *, key: str) -> str: ...
    async def transfer(
        self, *, charge_id: str, account: str, amount: int, currency: str, order_id: str, key: str
    ) -> str: ...
    async def reverse_transfer(self, transfer_id: str, amount: int, *, key: str) -> str: ...
    async def upload_evidence(self, name: str, content: bytes, *, key: str) -> str: ...
    async def submit_evidence(
        self, dispute_id: str, evidence: dict[str, str], *, key: str
    ) -> str: ...


class StripeGateway:
    def __init__(self, secret_key: str, api_base: str) -> None:
        if not secret_key.startswith(("sk_test_", "rk_test_")):
            raise ValueError("Countersign only runs with Stripe test keys")
        self._client = stripe.StripeClient(
            secret_key,
            base_addresses={"api": api_base, "files": api_base.replace("//api.", "//files.")},
            http_client=stripe.HTTPXClient(timeout=TIMEOUT_SECONDS),
            max_network_retries=0,
        )

    async def charge(self, request: ChargeRequest) -> Payment:
        params: Any = {
            "amount": request.amount,
            "currency": request.currency,
            "confirm": True,
            "description": request.description,
            "transfer_group": request.order_id,
            "metadata": {"order_id": request.order_id},
            "expand": ["latest_charge"],
        }
        options: Any = {"idempotency_key": request.idempotency_key}
        if request.payment_token.startswith("spt_"):
            params["payment_method_data"] = {"shared_payment_granted_token": request.payment_token}
            options["stripe_version"] = SPT_API_VERSION
        else:
            params["payment_method"] = request.payment_token
            params["automatic_payment_methods"] = {"enabled": True, "allow_redirects": "never"}
        intent = await _call(lambda: self._client.v1.payment_intents.create_async(params, options))
        if intent["status"] != "succeeded":
            raise CardDeclined("The card needs a step this checkout cannot run", intent["status"])
        charge = intent["latest_charge"]
        return Payment(
            intent_id=intent["id"],
            charge_id=charge["id"],
            amount=intent["amount"],
            risk_level=(charge["outcome"] or {}).get("risk_level") or "unknown",
        )

    async def refund(self, charge_id: str, amount: int, *, key: str) -> str:
        refund = await _call(
            lambda: self._client.v1.refunds.create_async(
                {"charge": charge_id, "amount": amount}, {"idempotency_key": key}
            )
        )
        return str(refund["id"])

    async def transfer(
        self, *, charge_id: str, account: str, amount: int, currency: str, order_id: str, key: str
    ) -> str:
        transfer = await _call(
            lambda: self._client.v1.transfers.create_async(
                {
                    "amount": amount,
                    "currency": currency,
                    "destination": account,
                    # Ties the transfer to this charge, so it never spends other buyers' funds.
                    "source_transaction": charge_id,
                    "metadata": {"order_id": order_id},
                },
                {"idempotency_key": key},
            )
        )
        return str(transfer["id"])

    async def reverse_transfer(self, transfer_id: str, amount: int, *, key: str) -> str:
        reversal = await _call(
            lambda: self._client.v1.transfers.reversals.create_async(
                transfer_id, {"amount": amount}, {"idempotency_key": key}
            )
        )
        return str(reversal["id"])

    async def upload_evidence(self, name: str, content: bytes, *, key: str) -> str:
        upload = await _call(
            lambda: self._client.v1.files.create_async(
                {
                    "purpose": "dispute_evidence",
                    "file": _NamedFile(name, content),
                },
                {"idempotency_key": key},
            )
        )
        return str(upload["id"])

    async def submit_evidence(self, dispute_id: str, evidence: dict[str, str], *, key: str) -> str:
        params: Any = {"evidence": evidence, "submit": True}
        dispute = await _call(
            lambda: self._client.v1.disputes.update_async(
                dispute_id, params, {"idempotency_key": key}
            )
        )
        return str(dispute["status"])


async def _call(request: Callable[[], Awaitable[Any]]) -> dict[str, Any]:
    """Run a request, waiting out short outages. Safe because every write has a key."""
    for delay in RETRY_DELAYS:
        try:
            return await _once(request)
        except StripeTransient:
            await asyncio.sleep(delay)
    return await _once(request)


async def _once(request: Callable[[], Awaitable[Any]]) -> dict[str, Any]:
    try:
        reply: dict[str, Any] = (await request()).to_dict()
        return reply
    except stripe.CardError as exc:
        raise CardDeclined(exc.user_message or "The card was declined", exc.code or "") from exc
    except (stripe.RateLimitError, stripe.APIConnectionError) as exc:
        raise StripeTransient(type(exc).__name__) from exc
    except stripe.StripeError as exc:
        if exc.http_status is None or exc.http_status >= 500 or exc.http_status == 409:
            raise StripeTransient(type(exc).__name__) from exc
        raise StripeRejected(exc.user_message or str(exc), exc.code or "") from exc


class _NamedFile(BytesIO):
    """The Stripe library takes file uploads as a readable object with a name."""

    def __init__(self, name: str, content: bytes) -> None:
        super().__init__(content)
        self.name = name


def parse_event(payload: bytes, signature: str, secret: str) -> dict[str, Any] | None:
    """Return the event only when Stripe's signature is valid and recent."""
    try:
        event = stripe.Webhook.construct_event(payload, signature, secret)
    except (ValueError, stripe.SignatureVerificationError):
        return None
    result: dict[str, Any] = event.to_dict()
    return result
