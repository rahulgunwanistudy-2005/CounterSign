"""The storefront page's own checkout, for people buying in a browser."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from apps.api.deps import AppDep, IdPath
from apps.api.limits import limit, spend_daily
from packages.application import checkout, tokens
from packages.application.app import App
from packages.application.mail import NoMailer
from packages.storage.models import Order

router = APIRouter(prefix="/v1/checkouts", tags=["Shop"])
CALLER = checkout.Caller("web", None)


class NewCheckout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_ids: list[Annotated[str, Field(max_length=80)]] = Field(min_length=1, max_length=20)
    email: EmailStr


class NewCheckoutReply(BaseModel):
    session_id: str
    amount: int
    currency: str


class PayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payment_method: str = Field(max_length=80)


class PayReply(BaseModel):
    order_id: str
    # Filled only in demo mode without an email provider, so a visitor can finish the flow.
    demo_inbox_url: str | None


def shop_limit(request: Request) -> None:
    limit(request, "shop", per_minute=20)


def demo_inbox(app: App, order: Order) -> str | None:
    if not (app.settings.demo_mode and isinstance(app.mailer, NoMailer)):
        return None
    token = tokens.issue(app.settings, tokens.TokenKind.BUYER, order.id, app.now())
    return checkout.buyer_url(app, token)


@router.post("", status_code=201, dependencies=[Depends(shop_limit)])
async def start(app: AppDep, body: NewCheckout) -> NewCheckoutReply:
    session = await checkout.create(app, CALLER, body.product_ids, buyer={"email": body.email})
    cart = checkout.to_cart(session)
    return NewCheckoutReply(session_id=session.id, amount=cart.total, currency=cart.currency)


@router.post("/{session_id}/pay", dependencies=[Depends(shop_limit)])
async def pay(app: AppDep, session_id: IdPath, body: PayRequest) -> PayReply:
    if app.settings.demo_mode and not await spend_daily(
        app, "orders", app.settings.demo_orders_per_day
    ):
        raise HTTPException(429, "The demo reached today's order limit")
    order = await checkout.complete(app, CALLER, session_id, payment_token=body.payment_method)
    return PayReply(order_id=order.id, demo_inbox_url=demo_inbox(app, order))
