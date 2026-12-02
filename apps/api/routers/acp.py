"""Agentic Commerce Protocol, version 2026-04-17."""

from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse

from apps.api.deps import AppDep, agent_for_key
from apps.api.idempotency import IdempotencyError, Reply, run_once
from packages.application import checkout, tokens
from packages.application.app import App
from packages.domain.checkout import CartLine, SessionStatus
from packages.protocols import acp_models as acp
from packages.protocols import ap2
from packages.protocols.ucp import ACP_VERSION
from packages.storage.models import CheckoutSession, Order

router = APIRouter(prefix="/acp/checkout_sessions", tags=["ACP"])

MANDATE_FIELD = "ap2_checkout_mandate"
HANDLER_ID = "stripe_test"
SPEC_BASE = "https://docs.stripe.com/agentic-commerce/concepts/shared-payment-tokens"


class AcpError(Exception):
    def __init__(self, status: int, code: str, message: str, param: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.param = param


def error_body(status: int, code: str, message: str, param: str | None = None) -> dict[str, Any]:
    kind = (
        acp.Type10.service_unavailable
        if status >= 500 or status == 429
        else acp.Type10.processing_error
        if status == 402
        else acp.Type10.invalid_request
    )
    return acp.Error(type=kind, code=code, message=message, param=param).model_dump(
        mode="json", exclude_none=True
    )


def acp_caller(
    app: AppDep,
    authorization: Annotated[str | None, Header()] = None,
    api_version: Annotated[str | None, Header()] = None,
) -> checkout.Caller:
    agent = agent_for_key(app, authorization)
    if agent is None:
        raise AcpError(401, "unauthorized", "Send a valid bearer key")
    if api_version != ACP_VERSION:
        raise AcpError(400, "unsupported_api_version", f"Send API-Version: {ACP_VERSION}")
    return checkout.Caller("acp", agent)


CallerDep = Annotated[checkout.Caller, Depends(acp_caller)]


def _totals(amount: int, label: str = "Total") -> list[acp.Total]:
    return [
        acp.Total(type=acp.Type3.subtotal, display_text="Subtotal", amount=amount),
        acp.Total(type=acp.Type3.total, display_text=label, amount=amount),
    ]


def _line(line: CartLine) -> acp.LineItem:
    return acp.LineItem(
        id=f"li_{line.product_id}",
        item=acp.Item(id=line.product_id, name=line.title, unit_amount=line.unit_amount),
        quantity=line.quantity,
        name=line.title,
        unit_amount=line.unit_amount,
        product_id=line.product_id,
        max_quantity_per_order=checkout.MAX_QUANTITY,
        totals=_totals(line.total),
    )


def _handler(app: App) -> acp.PaymentHandler:
    return acp.PaymentHandler.model_validate(
        {
            "id": HANDLER_ID,
            "name": "com.stripe.shared_payment_token",
            "display_name": "Stripe test mode",
            "version": ACP_VERSION,
            "spec": SPEC_BASE,
            "requires_delegate_payment": False,
            "requires_pci_compliance": False,
            "psp": "stripe",
            "config_schema": SPEC_BASE,
            "instrument_schemas": [SPEC_BASE],
            "config": {
                "mode": "test",
                "accepts": ["pm_card_*", "spt_*"],
                "ap2_issuer": app.settings.api_url,
                "ap2_mandate_field": f"instrument.credential.{MANDATE_FIELD}",
            },
        }
    )


def _session(app: App, session: CheckoutSession, order: Order | None = None) -> dict[str, Any]:
    cart = checkout.to_cart(session)
    web = app.settings.web_url
    metadata: dict[str, Any] = {"ap2_checkout_jwt": checkout.signed_checkout(app, session)}
    if order is not None:
        metadata = {
            "order_token": tokens.issue(app.settings, tokens.TokenKind.ORDER, order.id, app.now())
        }
        if order.ap2 is not None:
            metadata["ap2_checkout_receipt"] = ap2.checkout_receipt(
                app.settings.ap2_key,
                issuer=app.settings.api_url,
                reference=order.ap2["reference"],
                order_id=order.id,
                error=None,
                now=app.now(),
            )
    body = acp.CheckoutSession.model_validate(
        {
            "id": session.id,
            "protocol": {"version": ACP_VERSION},
            "capabilities": {"payment": {"handlers": [_handler(app)]}, "interventions": {}},
            "buyer": session.buyer,
            "status": session.status,
            "currency": session.currency,
            "line_items": [_line(line) for line in cart.lines],
            "fulfillment_options": [
                {
                    "type": "digital",
                    "id": "instant_download",
                    "title": "Instant download",
                    "totals": [
                        acp.Total(type=acp.Type3.fulfillment, display_text="Download", amount=0)
                    ],
                }
            ],
            "totals": _totals(cart.total),
            "messages": [
                {
                    "type": "info",
                    "content_type": "plain",
                    "content": "Stripe test mode. No real money moves.",
                }
            ],
            "links": [{"type": "return_policy", "title": "Refund policy", "url": f"{web}/connect"}],
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "expires_at": session.expires_at,
            "metadata": metadata,
        }
    ).model_dump(mode="json", exclude_none=True)
    if order is not None:
        body["order"] = acp.Order.model_validate(
            {
                "id": order.id,
                "checkout_session_id": session.id,
                "permalink_url": checkout.receipt_url(app, order.id),
                "status": "confirmed",
            }
        ).model_dump(mode="json", exclude_none=True, exclude_unset=True)
    return body


def _scope(caller: checkout.Caller) -> str:
    return f"acp:{caller.agent_name}"


def _ids(items: list[acp.Item]) -> list[str]:
    return [item.id for item in items]


def _buyer(buyer: acp.Buyer | None) -> dict[str, Any] | None:
    return buyer.model_dump(mode="json", exclude_none=True) if buyer else None


def _fail(exc: checkout.CheckoutError) -> Reply:
    return exc.status, error_body(exc.status, exc.code, exc.message, exc.param)


@router.post("", status_code=201, response_model=acp.CheckoutSession)
async def create_session(
    app: AppDep, caller: CallerDep, request: Request, body: acp.CheckoutSessionCreateRequest
) -> JSONResponse:
    async def work() -> Reply:
        try:
            session = await checkout.create(
                app,
                caller,
                _ids(body.line_items),
                currency=body.currency,
                buyer=_buyer(body.buyer),
            )
        except checkout.CheckoutError as exc:
            return _fail(exc)
        return 201, _session(app, session)

    return await run_once(app, request, _scope(caller), work)


@router.get("/{session_id}", response_model=acp.CheckoutSession)
async def get_session(app: AppDep, caller: CallerDep, session_id: str) -> JSONResponse:
    session = await checkout.get(app, caller, session_id)
    order = None
    if session.status == SessionStatus.COMPLETED:
        order = await checkout.order_for_session(app, session.id)
    return JSONResponse(_session(app, session, order))


@router.post("/{session_id}", response_model=acp.CheckoutSession)
async def update_session(
    app: AppDep,
    caller: CallerDep,
    request: Request,
    session_id: str,
    body: acp.CheckoutSessionUpdateRequest,
) -> JSONResponse:
    async def work() -> Reply:
        try:
            session = await checkout.change(
                app,
                caller,
                session_id,
                product_ids=_ids(body.line_items) if body.line_items is not None else None,
                buyer=_buyer(body.buyer),
            )
        except checkout.CheckoutError as exc:
            return _fail(exc)
        return 200, _session(app, session)

    return await run_once(app, request, _scope(caller), work)


@router.post("/{session_id}/complete", response_model=acp.CheckoutSessionWithOrder)
async def complete_session(
    app: AppDep,
    caller: CallerDep,
    request: Request,
    session_id: str,
    body: acp.CheckoutSessionCompleteRequest,
) -> JSONResponse:
    payment = body.payment_data.root
    if not isinstance(payment, acp.PaymentData1) or payment.instrument is None:
        raise AcpError(400, "unsupported", "Send a payment instrument", "$.payment_data")
    credential = payment.instrument.credential
    mandate = (credential.model_extra or {}).get(MANDATE_FIELD)

    async def work() -> Reply:
        try:
            order = await checkout.complete(
                app,
                caller,
                session_id,
                payment_token=credential.token,
                buyer=_buyer(body.buyer),
                ap2_mandate=mandate,
            )
        except checkout.CheckoutError as exc:
            return _fail(exc)
        session = await checkout.get(app, caller, session_id)
        return 200, _session(app, session, order)

    return await run_once(app, request, _scope(caller), work)


@router.post("/{session_id}/cancel", response_model=acp.CheckoutSession)
async def cancel_session(
    app: AppDep, caller: CallerDep, request: Request, session_id: str
) -> JSONResponse:
    async def work() -> Reply:
        try:
            session = await checkout.cancel(app, caller, session_id)
        except checkout.CheckoutError as exc:
            return _fail(exc)
        return 200, _session(app, session)

    return await run_once(app, request, _scope(caller), work)


def handle_error(exc: Exception) -> JSONResponse:
    """Every failure on this surface uses the protocol's error shape."""
    headers = {}
    if isinstance(exc, (AcpError, checkout.CheckoutError)):
        status, body = exc.status, error_body(exc.status, exc.code, exc.message, exc.param)
    elif isinstance(exc, IdempotencyError):
        status, body = exc.status, error_body(exc.status, exc.code, exc.message)
        if status == 409:
            headers["Retry-After"] = "1"
    else:
        status, body = 503, error_body(503, "unavailable", "Try again with the same key")
        headers["Retry-After"] = "2"
    return JSONResponse(body, status, headers)


def request_id() -> str:
    return f"req_{uuid4().hex}"
