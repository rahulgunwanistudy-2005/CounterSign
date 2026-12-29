"""The only module that talks to Razorpay. Test mode only.

Razorpay's REST API does not take idempotency keys for refunds or transfer reversals, so every
money-moving call here is check-then-act: before creating, list what already exists for the
payment or transfer and look for our key in the notes. A retry after a timeout therefore finds
the refund the first attempt made instead of refunding twice.

Route: an order can carry a transfer of the creator's share to their linked account, held with
`on_hold`. The hold is changed with PATCH /transfers/:id and the share is pulled back with a
reversal, so the refund never comes out of the platform's own money while the hold lasts.
"""

import asyncio
import hashlib
import hmac
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

TIMEOUT_SECONDS = 20
RETRY_DELAYS = (0.25, 1.0)
KEY_NOTE = "countersign_key"


class RazorpayTransient(Exception):
    """Rate limit, outage or network trouble. Safe to retry: every write is check-then-act."""


class RazorpayRejected(Exception):
    """Razorpay understood the request and refused it. Retrying will not help."""

    def __init__(self, description: str, code: str) -> None:
        super().__init__(description)
        self.code = code


@dataclass(frozen=True, slots=True)
class TransferSpec:
    account: str
    amount: int
    hold_until: datetime


@dataclass(frozen=True, slots=True)
class Order:
    id: str
    amount: int
    currency: str
    status: str


@dataclass(frozen=True, slots=True)
class Payment:
    id: str
    order_id: str
    amount: int
    currency: str
    status: str
    method: str


@dataclass(frozen=True, slots=True)
class Transfer:
    id: str
    amount: int
    reversed: int
    on_hold: bool
    hold_until: datetime | None
    account: str


@dataclass(frozen=True, slots=True)
class Refund:
    id: str
    amount: int
    status: str


class PaymentRails(Protocol):
    @property
    def key_id(self) -> str: ...
    @property
    def simulated(self) -> bool: ...
    def signature_ok(self, order_id: str, payment_id: str, signature: str) -> bool: ...
    async def create_order(
        self,
        *,
        amount: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
        transfer: TransferSpec | None,
    ) -> Order: ...
    async def payment(self, payment_id: str) -> Payment: ...
    async def capture(self, payment: Payment) -> Payment: ...
    async def transfers(self, payment_id: str) -> list[Transfer]: ...
    async def set_hold(self, transfer_id: str, *, until: datetime | None) -> Transfer: ...
    async def release(self, transfer_id: str) -> Transfer: ...
    async def reverse(self, transfer_id: str, amount: int, *, key: str) -> str: ...
    async def refund(self, payment_id: str, amount: int, *, key: str) -> Refund: ...


def sign(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def webhook_signature_ok(body: bytes, signature: str, secret: str) -> bool:
    return bool(signature) and hmac.compare_digest(sign(secret, body), signature)


class RazorpayClient:
    def __init__(
        self,
        key_id: str,
        key_secret: str,
        api_base: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        simulated: bool = False,
    ) -> None:
        if not key_id.startswith("rzp_test_"):
            raise ValueError("CounterSign only runs with Razorpay test keys (rzp_test_...)")
        self._key_id = key_id
        self._secret = key_secret
        self._simulated = simulated
        self._http = httpx.AsyncClient(
            base_url=api_base.rstrip("/") + "/v1",
            auth=(key_id, key_secret),
            timeout=TIMEOUT_SECONDS,
            transport=transport,
            headers={"User-Agent": "CounterSign/2.0"},
        )

    @property
    def key_id(self) -> str:
        return self._key_id

    @property
    def simulated(self) -> bool:
        return self._simulated

    def signature_ok(self, order_id: str, payment_id: str, signature: str) -> bool:
        """Razorpay Checkout's handler signature: HMAC-SHA256 of 'order_id|payment_id'."""
        expected = sign(self._secret, f"{order_id}|{payment_id}".encode())
        return bool(signature) and hmac.compare_digest(expected, signature)

    async def create_order(
        self,
        *,
        amount: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
        transfer: TransferSpec | None,
    ) -> Order:
        body: dict[str, Any] = {
            "amount": amount,
            "currency": currency,
            "receipt": receipt[:40],
            "notes": notes,
        }
        if transfer is not None:
            body["transfers"] = [
                {
                    "account": transfer.account,
                    "amount": transfer.amount,
                    "currency": currency,
                    "on_hold": 1,
                    "on_hold_until": int(transfer.hold_until.timestamp()),
                    "notes": notes,
                }
            ]
        data = await self._call("POST", "/orders", body)
        return Order(data["id"], data["amount"], data["currency"], data["status"])

    async def payment(self, payment_id: str) -> Payment:
        return _payment(await self._call("GET", f"/payments/{payment_id}"))

    async def capture(self, payment: Payment) -> Payment:
        if payment.status == "captured":
            return payment
        body = {"amount": payment.amount, "currency": payment.currency}
        try:
            return _payment(await self._call("POST", f"/payments/{payment.id}/capture", body))
        except RazorpayRejected:
            # A capture that raced another capture: read the truth.
            fresh = await self.payment(payment.id)
            if fresh.status == "captured":
                return fresh
            raise

    async def transfers(self, payment_id: str) -> list[Transfer]:
        data = await self._call("GET", f"/payments/{payment_id}/transfers")
        return [_transfer(item) for item in data.get("items", [])]

    async def set_hold(self, transfer_id: str, *, until: datetime | None) -> Transfer:
        body: dict[str, Any] = {"on_hold": 1}
        if until is not None:
            body["on_hold_until"] = int(until.timestamp())
        return _transfer(await self._call("PATCH", f"/transfers/{transfer_id}", body))

    async def release(self, transfer_id: str) -> Transfer:
        return _transfer(await self._call("PATCH", f"/transfers/{transfer_id}", {"on_hold": 0}))

    async def reverse(self, transfer_id: str, amount: int, *, key: str) -> str:
        existing = await self._call("GET", f"/transfers/{transfer_id}/reversals")
        for item in existing.get("items", []):
            if (item.get("notes") or {}).get(KEY_NOTE) == key:
                return str(item["id"])
        body = {"amount": amount, "notes": {KEY_NOTE: key}}
        data = await self._call("POST", f"/transfers/{transfer_id}/reversals", body)
        return str(data["id"])

    async def refund(self, payment_id: str, amount: int, *, key: str) -> Refund:
        existing = await self._call("GET", f"/payments/{payment_id}/refunds")
        for item in existing.get("items", []):
            if (item.get("notes") or {}).get(KEY_NOTE) == key:
                return Refund(item["id"], item["amount"], item["status"])
        body = {"amount": amount, "speed": "normal", "receipt": key[:40], "notes": {KEY_NOTE: key}}
        data = await self._call("POST", f"/payments/{payment_id}/refund", body)
        return Refund(data["id"], data["amount"], data["status"])

    async def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        async def once() -> Any:
            return await self._once(method, path, body)

        return await _retrying(once)

    async def _once(self, method: str, path: str, body: dict[str, Any] | None) -> Any:
        try:
            response = await self._http.request(method, path, json=body)
        except httpx.HTTPError as exc:
            raise RazorpayTransient(type(exc).__name__) from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise RazorpayTransient(f"HTTP {response.status_code}")
        try:
            data = response.json()
        except ValueError as exc:
            raise RazorpayTransient("unreadable reply") from exc
        if response.status_code >= 400:
            error = data.get("error") or {}
            raise RazorpayRejected(
                str(error.get("description") or "Razorpay refused the request"),
                str(error.get("code") or response.status_code),
            )
        return data

    async def aclose(self) -> None:
        await self._http.aclose()


async def _retrying(request: Callable[[], Awaitable[Any]]) -> Any:
    for delay in RETRY_DELAYS:
        try:
            return await request()
        except RazorpayTransient:
            await asyncio.sleep(delay)
    return await request()


def _payment(data: dict[str, Any]) -> Payment:
    return Payment(
        id=data["id"],
        order_id=data.get("order_id") or "",
        amount=data["amount"],
        currency=data["currency"],
        status=data["status"],
        method=data.get("method") or "unknown",
    )


def _transfer(data: dict[str, Any]) -> Transfer:
    until = data.get("on_hold_until")
    return Transfer(
        id=data["id"],
        amount=data["amount"],
        reversed=data.get("amount_reversed") or 0,
        on_hold=bool(data.get("on_hold")),
        hold_until=datetime.fromtimestamp(until, UTC) if until else None,
        account=data.get("recipient") or data.get("account") or "",
    )
