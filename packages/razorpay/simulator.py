"""A local stand-in for the parts of Razorpay test mode that CounterSign uses.

It runs inside the API process when no Razorpay test keys are set, reached through an in-memory
transport, so the whole product works on a laptop or a free host with no account. It keeps the
real API's shapes, its error format, Checkout's handler signature, Route holds, reversals and
refunds, and it signs webhooks the way Razorpay does. Every page that shows a payment made here
says "Razorpay simulator".

It is not a full Razorpay. It does not model settlements, disputes or payment methods beyond a
test UPI ID that succeeds (success@razorpay) or fails (failure@razorpay).

With a StateStore it loads its orders, payments, transfers, refunds and reversals once and saves
them after every call, so a restart, or a seed run in another process, does not forget them.
"""

import asyncio
import base64
import json
import secrets
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from packages.razorpay.gateway import sign

KEY_ID = "rzp_test_simulator"
KEY_SECRET = "simulator-secret-not-for-production"  # noqa: S105 (a fixed local test value)
WEBHOOK_SECRET = "simulator-webhook-secret"  # noqa: S105 (a fixed local test value)
SUCCESS_VPA = "success@razorpay"
FAILURE_VPA = "failure@razorpay"

type WebhookSink = Callable[[bytes, str, str], Coroutine[Any, Any, None]]


def _id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(7)}"


def _error(status: int, description: str, code: str = "BAD_REQUEST_ERROR") -> JSONResponse:
    return JSONResponse({"error": {"code": code, "description": description}}, status)


class StateStore(Protocol):
    async def load(self) -> dict[str, Any] | None: ...
    async def save(self, state: dict[str, Any]) -> None: ...


_KEPT = ("orders", "payments", "transfers", "refunds", "reversals")


class SimulatedDecline(Exception):
    """The simulated payment sheet refused the payment."""


@dataclass
class _State:
    orders: dict[str, dict[str, Any]] = field(default_factory=dict)
    payments: dict[str, dict[str, Any]] = field(default_factory=dict)
    transfers: dict[str, dict[str, Any]] = field(default_factory=dict)
    refunds: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    reversals: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    # Faults to inject, for tests: the next N calls to a path prefix fail with a 503.
    faults: dict[str, int] = field(default_factory=dict)


class Simulator:
    def __init__(
        self, now: Callable[[], datetime] | None = None, store: StateStore | None = None
    ) -> None:
        self.state = _State()
        self.now = now or (lambda: datetime.now(UTC))
        self.store = store
        self._loaded = store is None
        self._load_lock = asyncio.Lock()
        self._save_lock = asyncio.Lock()
        self.webhook_sink: WebhookSink | None = None
        self._deliveries: set[asyncio.Task[None]] = set()
        self.api = self._build_api()
        self.checkout = self._build_checkout()

    def fail_next(self, path_prefix: str, times: int = 1) -> None:
        self.state.faults[path_prefix] = times

    def _ts(self) -> int:
        return int(self.now().timestamp())

    async def load(self) -> None:
        """Read the saved state once, before the first call that needs it."""
        if self._loaded or self.store is None:
            return
        async with self._load_lock:
            if self._loaded:
                return
            saved = await self.store.load() or {}
            for name in _KEPT:
                getattr(self.state, name).update(saved.get(name, {}))
            self._loaded = True

    async def save(self) -> None:
        if self.store is None:
            return
        # The snapshot is taken inside the lock, so the last write is always the newest state.
        async with self._save_lock:
            snapshot = json.loads(json.dumps({name: getattr(self.state, name) for name in _KEPT}))
            await self.store.save(snapshot)

    def _build_api(self) -> FastAPI:
        api = FastAPI(title="Razorpay simulator", docs_url=None, redoc_url=None, openapi_url=None)
        state = self.state

        @api.middleware("http")
        async def auth_and_faults(request: Request, call_next: Any) -> Any:
            if request.headers.get("authorization", "") != _basic(KEY_ID, KEY_SECRET):
                return _error(401, "The api key provided is invalid", "BAD_REQUEST_ERROR")
            for prefix, left in list(state.faults.items()):
                if left > 0 and request.url.path.startswith(prefix):
                    state.faults[prefix] = left - 1
                    return _error(503, "Service unavailable", "SERVER_ERROR")
            await self.load()
            response = await call_next(request)
            await self.save()
            return response

        @api.post("/v1/orders")
        async def create_order(request: Request) -> Any:
            body = await request.json()
            amount = body.get("amount")
            if not isinstance(amount, int) or amount < 100:
                return _error(400, "The amount must be at least INR 1.00")
            if body.get("currency") != "INR":
                return _error(400, "Currency is not supported")
            for spec in body.get("transfers") or []:
                if not str(spec.get("account", "")).startswith("acc_"):
                    return _error(400, "The account id is invalid")
                if spec.get("amount", 0) > amount:
                    return _error(400, "Transfer amount exceeds the order amount")
            order = {
                "id": _id("order"),
                "entity": "order",
                "amount": amount,
                "amount_paid": 0,
                "amount_due": amount,
                "currency": "INR",
                "receipt": body.get("receipt"),
                "status": "created",
                "notes": body.get("notes") or {},
                "created_at": self._ts(),
                "_transfers": body.get("transfers") or [],
            }
            state.orders[order["id"]] = order
            return _public(order)

        @api.get("/v1/payments/{payment_id}")
        async def get_payment(payment_id: str) -> Any:
            payment = state.payments.get(payment_id)
            return _public(payment) if payment else _error(400, "The id provided does not exist")

        @api.post("/v1/payments/{payment_id}/capture")
        async def capture(payment_id: str, request: Request) -> Any:
            payment = state.payments.get(payment_id)
            if payment is None:
                return _error(400, "The id provided does not exist")
            body = await request.json()
            if payment["status"] == "captured":
                return _error(400, "This payment has already been captured")
            if payment["status"] != "authorized":
                return _error(400, "Only authorized payments can be captured")
            if body.get("amount") != payment["amount"]:
                return _error(400, "Capture amount must be equal to the amount authorized")
            payment["status"] = "captured"
            payment["captured"] = True
            order = state.orders[payment["order_id"]]
            order["status"] = "paid"
            order["amount_paid"] = order["amount"]
            order["amount_due"] = 0
            for spec in order["_transfers"]:
                transfer = {
                    "id": _id("trf"),
                    "entity": "transfer",
                    "source": payment_id,
                    "recipient": spec["account"],
                    "amount": spec["amount"],
                    "currency": "INR",
                    "amount_reversed": 0,
                    "on_hold": bool(spec.get("on_hold")),
                    "on_hold_until": spec.get("on_hold_until"),
                    "notes": spec.get("notes") or {},
                    "created_at": self._ts(),
                }
                state.transfers[transfer["id"]] = transfer
            await self._emit("payment.captured", {"payment": {"entity": _public(payment)}})
            return _public(payment)

        @api.get("/v1/payments/{payment_id}/transfers")
        async def payment_transfers(payment_id: str) -> Any:
            items = [self._settle(t) for t in state.transfers.values() if t["source"] == payment_id]
            return {"entity": "collection", "count": len(items), "items": items}

        @api.patch("/v1/transfers/{transfer_id}")
        async def patch_transfer(transfer_id: str, request: Request) -> Any:
            transfer = state.transfers.get(transfer_id)
            if transfer is None:
                return _error(400, "The id provided does not exist")
            body = await request.json()
            self._settle(transfer)
            if transfer.get("settled") and body.get("on_hold"):
                return _error(400, "The transfer has already been settled")
            transfer["on_hold"] = bool(body.get("on_hold"))
            transfer["on_hold_until"] = body.get("on_hold_until") if transfer["on_hold"] else None
            return self._settle(transfer)

        @api.get("/v1/transfers/{transfer_id}/reversals")
        async def list_reversals(transfer_id: str) -> Any:
            items = state.reversals.get(transfer_id, [])
            return {"entity": "collection", "count": len(items), "items": items}

        @api.post("/v1/transfers/{transfer_id}/reversals")
        async def reverse(transfer_id: str, request: Request) -> Any:
            transfer = state.transfers.get(transfer_id)
            if transfer is None:
                return _error(400, "The id provided does not exist")
            body = await request.json()
            amount = body.get("amount", transfer["amount"] - transfer["amount_reversed"])
            if not isinstance(amount, int) or amount <= 0:
                return _error(400, "The amount must be a positive integer")
            if transfer["amount_reversed"] + amount > transfer["amount"]:
                return _error(400, "The reversal amount exceeds the amount left on the transfer")
            transfer["amount_reversed"] += amount
            reversal = {
                "id": _id("rvrsl"),
                "entity": "reversal",
                "transfer_id": transfer_id,
                "amount": amount,
                "currency": "INR",
                "notes": body.get("notes") or {},
                "created_at": self._ts(),
            }
            state.reversals.setdefault(transfer_id, []).append(reversal)
            return reversal

        @api.get("/v1/payments/{payment_id}/refunds")
        async def list_refunds(payment_id: str) -> Any:
            items = state.refunds.get(payment_id, [])
            return {"entity": "collection", "count": len(items), "items": items}

        @api.post("/v1/payments/{payment_id}/refund")
        async def refund(payment_id: str, request: Request) -> Any:
            payment = state.payments.get(payment_id)
            if payment is None:
                return _error(400, "The id provided does not exist")
            if payment["status"] not in ("captured", "refunded"):
                return _error(400, "The payment has not been captured")
            body = await request.json()
            amount = body.get("amount", payment["amount"] - payment["amount_refunded"])
            if not isinstance(amount, int) or amount <= 0:
                return _error(400, "The amount must be a positive integer")
            if payment["amount_refunded"] + amount > payment["amount"]:
                return _error(400, "The refund amount exceeds the amount left on the payment")
            payment["amount_refunded"] += amount
            if payment["amount_refunded"] == payment["amount"]:
                payment["status"] = "refunded"
            item = {
                "id": _id("rfnd"),
                "entity": "refund",
                "payment_id": payment_id,
                "amount": amount,
                "currency": "INR",
                "receipt": body.get("receipt"),
                "notes": body.get("notes") or {},
                "status": "processed",
                "speed_processed": "normal",
                "created_at": self._ts(),
            }
            state.refunds.setdefault(payment_id, []).append(item)
            await self._emit("refund.processed", {"refund": {"entity": item}})
            return item

        return api

    def _build_checkout(self) -> APIRouter:
        """What the browser calls in place of Razorpay Checkout's payment sheet."""
        router = APIRouter()

        @router.post("/pay")
        async def pay(request: Request) -> Any:
            body = await request.json()
            await self.load()
            try:
                return self.pay(str(body.get("order_id", "")), str(body.get("vpa") or SUCCESS_VPA))
            except SimulatedDecline as exc:
                return _error(400, str(exc), "BAD_REQUEST_ERROR")
            finally:
                await self.save()

        return router

    def pay(self, order_id: str, vpa: str = SUCCESS_VPA) -> dict[str, str]:
        """What the buyer does in Checkout: approve a UPI request. Returns the handler result."""
        state = self.state
        order = state.orders.get(order_id)
        if order is None:
            raise SimulatedDecline("The order does not exist")
        if order["status"] == "paid":
            raise SimulatedDecline("This order has already been paid")
        payment = {
            "id": _id("pay"),
            "entity": "payment",
            "amount": order["amount"],
            "currency": "INR",
            "status": "authorized",
            "order_id": order["id"],
            "method": "upi",
            "vpa": vpa,
            "amount_refunded": 0,
            "captured": False,
            "created_at": self._ts(),
        }
        if vpa == FAILURE_VPA:
            payment["status"] = "failed"
            state.payments[payment["id"]] = payment
            raise SimulatedDecline("Payment failed: the UPI request was declined")
        if vpa != SUCCESS_VPA:
            raise SimulatedDecline(f"Use the test UPI ID {SUCCESS_VPA}")
        state.payments[payment["id"]] = payment
        return {
            "razorpay_payment_id": payment["id"],
            "razorpay_order_id": order["id"],
            "razorpay_signature": sign(KEY_SECRET, f"{order['id']}|{payment['id']}".encode()),
        }

    def _settle(self, transfer: dict[str, Any]) -> dict[str, Any]:
        """A held transfer settles by itself once its hold time passes, as on Razorpay."""
        until = transfer.get("on_hold_until")
        if transfer["on_hold"] and until and until <= self._ts():
            transfer["on_hold"] = False
        transfer["settled"] = not transfer["on_hold"]
        transfer["settlement_status"] = "settled" if transfer["settled"] else "on_hold"
        return transfer

    async def _emit(self, event: str, payload: dict[str, Any]) -> None:
        if self.webhook_sink is None:
            return
        body = json.dumps(
            {
                "entity": "event",
                "account_id": "acc_simulator",
                "event": event,
                "contains": list(payload),
                "payload": payload,
                "created_at": self._ts(),
            }
        ).encode()
        # Delivered after the reply, like a real webhook, so no caller waits on its own event.
        task: asyncio.Task[None] = asyncio.create_task(
            self.webhook_sink(body, sign(WEBHOOK_SECRET, body), _id("evt"))
        )
        self._deliveries.add(task)
        task.add_done_callback(self._deliveries.discard)

    async def drain(self) -> None:
        """Wait for webhooks in flight. Tests use this to make delivery deterministic."""
        while self._deliveries:
            await asyncio.gather(*list(self._deliveries), return_exceptions=True)


def _public(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if not key.startswith("_")}


def _basic(user: str, password: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
