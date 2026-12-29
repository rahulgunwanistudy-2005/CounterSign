"""Storefronts and checkout. A buyer pays through Razorpay Checkout (or the simulator)."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from apps.api.deps import AppDep, HandlePath
from apps.api.limits import limit, spend_daily
from packages.application import checkout, views

router = APIRouter(prefix="/v1", tags=["Store"])
SlugPath = HandlePath


class StartCheckout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr


class CheckoutStarted(BaseModel):
    order_id: str
    razorpay_order_id: str
    key_id: str
    amount: int
    currency: str
    simulated: bool
    product: str
    creator: str


class ConfirmPayment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    razorpay_payment_id: str = Field(pattern=r"^pay_[A-Za-z0-9]{6,40}$")
    razorpay_order_id: str = Field(pattern=r"^order_[A-Za-z0-9]{6,40}$")
    razorpay_signature: str = Field(pattern=r"^[0-9a-f]{64}$")


class Confirmed(BaseModel):
    order_id: str
    buyer_token: str


@router.get("/stores")
async def stores(app: AppDep) -> list[views.CreatorCard]:
    return await views.creators(app)


@router.get("/stores/{handle}")
async def store(app: AppDep, handle: HandlePath) -> views.StorefrontView:
    found = await views.storefront(app, handle)
    if found is None:
        raise HTTPException(404, "No such store")
    return found


@router.get("/stores/{handle}/products/{slug}")
async def product(app: AppDep, handle: HandlePath, slug: SlugPath) -> views.ProductView:
    found = await views.product(app, handle, slug)
    if found is None:
        raise HTTPException(404, "No such product")
    return found


@router.post("/stores/{handle}/products/{slug}/checkout")
async def start_checkout(
    app: AppDep, handle: HandlePath, slug: SlugPath, body: StartCheckout, request: Request
) -> CheckoutStarted:
    limit(request, "checkout", per_minute=20)
    if not await spend_daily(app, "orders", app.settings.orders_per_day):
        raise HTTPException(429, "The demo has taken all the orders it can today. Try tomorrow.")
    started = await checkout.start(app, handle=handle, slug=slug, email=str(body.email))
    return CheckoutStarted(
        order_id=started.order_id,
        razorpay_order_id=started.razorpay_order,
        key_id=started.key_id,
        amount=started.amount,
        currency=started.currency,
        simulated=started.simulated,
        product=started.product_title,
        creator=started.creator_name,
    )


@router.post("/orders/{order_id}/confirm")
async def confirm(app: AppDep, order_id: str, body: ConfirmPayment, request: Request) -> Confirmed:
    """Razorpay Checkout's success handler posts here. The signature is checked first."""
    limit(request, "confirm", per_minute=30)
    token = await checkout.confirm(
        app,
        order_id=order_id,
        payment_id=body.razorpay_payment_id,
        signature=body.razorpay_signature,
    )
    return Confirmed(order_id=order_id, buyer_token=token)
