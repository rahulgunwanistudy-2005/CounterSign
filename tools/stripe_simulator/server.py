"""A small stand-in for the parts of Stripe's test mode that Countersign uses.

It lets the whole product run on a laptop and in CI with no Stripe account, through the same
HTTP adapter that talks to Stripe. It keeps Stripe's rules that matter here: idempotency keys,
refund and reversal limits, one evidence submission per dispute, signed webhooks and the magic
evidence text that decides a test dispute. Everything lives in memory.
"""

import asyncio
import hashlib
import hmac
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

Deliver = Callable[[bytes, str], Awaitable[None]]
DISPUTE_REASONS = {
    "pm_card_createDispute": "fraudulent",
    "pm_card_createDisputeProductNotReceived": "product_not_received",
    "pm_card_createDisputeInquiry": "fraudulent",
}
RISK_LEVELS = {"pm_card_riskLevelElevated": "elevated", "pm_card_riskLevelHighest": "highest"}
FRAUD_WARNING = "pm_card_createIssuerFraudRecord"
RESPONSE_WINDOW = 7 * 86_400


class StripeError(Exception):
    def __init__(self, status: int, kind: str, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = {"error": {"type": kind, "message": message, "code": code}}


def invalid(message: str, code: str | None = None) -> StripeError:
    return StripeError(400, "invalid_request_error", message, code)


@dataclass
class State:
    charges: dict[str, dict[str, Any]] = field(default_factory=dict)
    intents: dict[str, dict[str, Any]] = field(default_factory=dict)
    refunds: dict[str, dict[str, Any]] = field(default_factory=dict)
    transfers: dict[str, dict[str, Any]] = field(default_factory=dict)
    disputes: dict[str, dict[str, Any]] = field(default_factory=dict)
    tokens: dict[str, dict[str, Any]] = field(default_factory=dict)
    files: dict[str, bytes] = field(default_factory=dict)
    replies: dict[str, tuple[str, int, dict[str, Any]]] = field(default_factory=dict)
    faults: list[int] = field(default_factory=list)
    issued: int = 0

    def new_id(self, prefix: str) -> str:
        self.issued += 1
        return f"{prefix}_sim_{self.issued:08d}"


def sign(payload: bytes, secret: str, now: int | None = None) -> str:
    moment = now or int(time.time())
    digest = hmac.new(secret.encode(), f"{moment}.".encode() + payload, hashlib.sha256)
    return f"t={moment},v1={digest.hexdigest()}"


def _nest(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """Stripe form encoding: `a[b][0]=c`."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        path = key.replace("]", "").split("[")
        node = result
        for part in path[:-1]:
            node = node.setdefault(part, {})
        node[path[-1]] = value
    return result


def create_simulator(secret: str, deliver: Deliver, *, event_delay: float = 0.0) -> FastAPI:
    app = FastAPI(title="Local Stripe simulator", docs_url=None, redoc_url=None)
    state = State()
    app.state.stripe = state
    background: set[asyncio.Task[None]] = set()

    def emit(kind: str, data: dict[str, Any]) -> None:
        event = {
            "id": state.new_id("evt"),
            "object": "event",
            "type": kind,
            "livemode": False,
            "created": int(time.time()),
            "data": {"object": json.loads(json.dumps(data))},
        }

        async def send() -> None:
            await asyncio.sleep(event_delay)
            payload = json.dumps(event).encode()
            await deliver(payload, sign(payload, secret))

        task = asyncio.create_task(send())
        background.add(task)
        task.add_done_callback(background.discard)

    @app.exception_handler(StripeError)
    async def _error(_: Request, exc: StripeError) -> JSONResponse:
        return JSONResponse(exc.body, exc.status)

    async def respond(request: Request, work: Callable[[dict[str, Any]], Any]) -> JSONResponse:
        """Check the key, inject faults, replay idempotent requests, then do the work."""
        if not request.headers.get("authorization", "").startswith("Bearer sk_test_"):
            raise StripeError(401, "invalid_request_error", "Use a test key")
        if state.faults:
            status = state.faults.pop(0)
            raise StripeError(status, "api_error", "injected fault")
        form = await request.form()
        params = _nest([(key, value) for key, value in form.items() if isinstance(value, str)])
        fingerprint = json.dumps([request.url.path, params], sort_keys=True)
        key = request.headers.get("idempotency-key")
        if key and key in state.replies:
            seen, status, body = state.replies[key]
            if seen != fingerprint:
                raise StripeError(400, "idempotency_error", "Key reused with other parameters")
            return JSONResponse(body, status)
        for item in form.values():
            if not isinstance(item, str):
                params["_upload"] = await item.read()
        status, body = 200, {}
        try:
            body = work(params)
        except StripeError as exc:
            status, body = exc.status, exc.body
        if key:
            state.replies[key] = (fingerprint, status, body)
        return JSONResponse(body, status)

    def pay(params: dict[str, Any]) -> dict[str, Any]:
        amount = int(params["amount"])
        method = params.get("payment_method", "")
        spt = params.get("payment_method_data", {}).get("shared_payment_granted_token")
        if spt:
            token = state.tokens.get(spt)
            if token is None or token["used"]:
                raise invalid("No such shared payment token", "resource_missing")
            if amount > token["max_amount"] or params["currency"] != token["currency"]:
                raise invalid("Outside the token's usage limits", "amount_too_large")
            token["used"] = True
            method = token["payment_method"]
        if method.startswith("pm_card_visa_chargeDeclined"):
            raise StripeError(402, "card_error", "Your card was declined.", "card_declined")
        if not method.startswith("pm_card_"):
            raise invalid("No such payment method", "resource_missing")
        charge = {
            "id": state.new_id("ch"),
            "object": "charge",
            "amount": amount,
            "amount_refunded": 0,
            "currency": params["currency"],
            "outcome": {"risk_level": RISK_LEVELS.get(method, "normal")},
        }
        intent = {
            "id": state.new_id("pi"),
            "object": "payment_intent",
            "status": "succeeded",
            "amount": amount,
            "amount_received": amount,
            "currency": params["currency"],
            "metadata": params.get("metadata", {}),
            "latest_charge": charge["id"],
        }
        state.charges[str(charge["id"])] = charge
        state.intents[str(intent["id"])] = intent
        emit("payment_intent.succeeded", intent)
        if method in DISPUTE_REASONS:
            dispute = {
                "id": state.new_id("du"),
                "object": "dispute",
                "charge": charge["id"],
                "amount": amount,
                "currency": params["currency"],
                "reason": DISPUTE_REASONS[method],
                "status": "needs_response",
                "evidence": {},
                "evidence_details": {"due_by": int(time.time()) + RESPONSE_WINDOW},
            }
            state.disputes[str(dispute["id"])] = dispute
            emit("charge.dispute.created", dispute)
        if method == FRAUD_WARNING:
            emit(
                "radar.early_fraud_warning.created",
                {"id": state.new_id("issfr"), "charge": charge["id"], "actionable": True},
            )
        return {**intent, "latest_charge": charge}

    def refund(params: dict[str, Any]) -> dict[str, Any]:
        charge = state.charges.get(params["charge"])
        if charge is None:
            raise invalid("No such charge", "resource_missing")
        amount = int(params["amount"])
        if amount > charge["amount"] - charge["amount_refunded"]:
            raise invalid("Refund is greater than the remaining amount", "charge_already_refunded")
        charge["amount_refunded"] += amount
        row = {"id": state.new_id("re"), "object": "refund", "amount": amount}
        state.refunds[str(row["id"])] = row
        return row

    def transfer(params: dict[str, Any]) -> dict[str, Any]:
        charge = state.charges.get(params["source_transaction"])
        if charge is None:
            raise invalid("No such charge", "resource_missing")
        amount = int(params["amount"])
        if amount > charge["amount"]:
            raise invalid("Transfer is greater than the charge")
        row = {
            "id": state.new_id("tr"),
            "object": "transfer",
            "amount": amount,
            "amount_reversed": 0,
            "destination": params["destination"],
        }
        state.transfers[str(row["id"])] = row
        return row

    def grant(params: dict[str, Any]) -> dict[str, Any]:
        limits = params["usage_limits"]
        token = {
            "id": state.new_id("spt"),
            "object": "shared_payment.granted_token",
            "payment_method": params["payment_method"],
            "max_amount": int(limits["max_amount"]),
            "currency": limits["currency"],
            "used": False,
        }
        state.tokens[str(token["id"])] = token
        return token

    def upload(params: dict[str, Any]) -> dict[str, Any]:
        if not params.get("_upload", b"").startswith(b"%PDF"):
            raise invalid("Expected a PDF")
        file_id = state.new_id("file")
        state.files[file_id] = params["_upload"]
        return {"id": file_id, "object": "file", "purpose": params["purpose"]}

    @app.post("/v1/payment_intents")
    async def _pay(request: Request) -> JSONResponse:
        return await respond(request, pay)

    @app.post("/v1/refunds")
    async def _refund(request: Request) -> JSONResponse:
        return await respond(request, refund)

    @app.post("/v1/transfers")
    async def _transfer(request: Request) -> JSONResponse:
        return await respond(request, transfer)

    @app.post("/v1/transfers/{transfer_id}/reversals")
    async def _reverse(request: Request, transfer_id: str) -> JSONResponse:
        def reverse(params: dict[str, Any]) -> dict[str, Any]:
            row = state.transfers.get(transfer_id)
            amount = int(params["amount"])
            if row is None or amount > row["amount"] - row["amount_reversed"]:
                raise invalid("Reversal is greater than what is left")
            row["amount_reversed"] += amount
            return {"id": state.new_id("trr"), "object": "transfer_reversal", "amount": amount}

        return await respond(request, reverse)

    @app.post("/v1/files")
    async def _upload(request: Request) -> JSONResponse:
        return await respond(request, upload)

    @app.post("/v1/test_helpers/shared_payment/granted_tokens")
    async def _grant(request: Request) -> JSONResponse:
        return await respond(request, grant)

    @app.post("/v1/disputes/{dispute_id}")
    async def _submit(request: Request, dispute_id: str) -> JSONResponse:
        def submit(params: dict[str, Any]) -> dict[str, Any]:
            dispute = state.disputes.get(dispute_id)
            if dispute is None:
                raise invalid("No such dispute", "resource_missing")
            if dispute["status"] != "needs_response":
                raise invalid("This dispute is already under review")
            dispute["evidence"] |= params.get("evidence", {})
            if params.get("submit") != "true":
                return dispute
            dispute["status"] = "under_review"
            reply = dict(dispute)
            emit("charge.dispute.updated", dispute)
            verdict = {"winning_evidence": "won", "losing_evidence": "lost"}
            text = dispute["evidence"].get("uncategorized_text", "")
            if text in verdict:
                dispute["status"] = verdict[text]
                emit("charge.dispute.closed", dispute)
            return reply

        return await respond(request, submit)

    @app.post("/_simulator/faults")
    async def _faults(request: Request) -> dict[str, int]:
        state.faults.extend(await request.json())
        return {"queued": len(state.faults)}

    @app.get("/_simulator/health")
    async def _health() -> dict[str, str]:
        return {"status": "ok"}

    return app
