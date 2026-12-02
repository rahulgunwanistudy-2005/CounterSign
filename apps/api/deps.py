"""Request dependencies: the app, the caller and what their token opens."""

import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Path, Request
from sqlalchemy import select

from packages.application import tokens
from packages.application.app import App
from packages.storage.models import Creator, Dispute, Order

_LOCAL_ID = r"^[a-z]+_[A-Za-z0-9_]{1,64}$"
IdPath = Annotated[str, Path(pattern=_LOCAL_ID)]


def get_app(request: Request) -> App:
    app: App = request.app.state.countersign
    return app


AppDep = Annotated[App, Depends(get_app)]


def bearer(authorization: str | None) -> str:
    scheme, _, value = (authorization or "").partition(" ")
    return value.strip() if scheme.lower() == "bearer" else ""


def agent_for_key(app: App, authorization: str | None) -> str | None:
    """Compare against every key, so timing does not reveal which one was close."""
    presented = bearer(authorization).encode()
    found = None
    for key, name in app.settings.agent_keys.items():
        if hmac.compare_digest(key.encode(), presented):
            found = name
    return found


async def _order_for(app: App, kind: tokens.TokenKind, authorization: str | None) -> Order:
    order_id = tokens.read(app.settings, kind, bearer(authorization), app.now())
    if order_id is None:
        raise HTTPException(401, "This link is not valid or has expired")
    async with app.sessions() as db:
        order = await db.get(Order, order_id)
    if order is None or order.paid_at is None:
        raise HTTPException(404, "No such order")
    return order


async def buyer_order(app: AppDep, authorization: Annotated[str | None, Header()] = None) -> Order:
    return await _order_for(app, tokens.TokenKind.BUYER, authorization)


async def agent_order(app: AppDep, authorization: Annotated[str | None, Header()] = None) -> Order:
    return await _order_for(app, tokens.TokenKind.ORDER, authorization)


async def paid_order(app: AppDep, order_id: IdPath) -> Order:
    async with app.sessions() as db:
        order = await db.get(Order, order_id)
    if order is None or order.paid_at is None:
        raise HTTPException(404, "No such order")
    return order


async def any_dispute(app: AppDep, dispute_id: IdPath) -> Dispute:
    async with app.sessions() as db:
        dispute = await db.get(Dispute, dispute_id)
    if dispute is None:
        raise HTTPException(404, "No such dispute")
    return dispute


async def creator_by_handle(app: AppDep, handle: str) -> Creator:
    async with app.sessions() as db:
        creator: Creator | None = await db.scalar(select(Creator).where(Creator.handle == handle))
    if creator is None:
        raise HTTPException(404, "No such shop")
    return creator


BuyerOrder = Annotated[Order, Depends(buyer_order)]
AgentOrder = Annotated[Order, Depends(agent_order)]
PaidOrder = Annotated[Order, Depends(paid_order)]
AnyDispute = Annotated[Dispute, Depends(any_dispute)]
CreatorByHandle = Annotated[Creator, Depends(creator_by_handle)]
