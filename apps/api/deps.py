"""Request dependencies: the app, the caller and what their token opens."""

import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Path, Request
from sqlalchemy import select

from packages.application import tokens
from packages.application.app import App
from packages.storage.models import Case, Creator, Order

_LOCAL_ID = r"^[a-z]+_[A-Za-z0-9_]{1,64}$"
IdPath = Annotated[str, Path(pattern=_LOCAL_ID)]
HandlePath = Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9-]{1,40}$")]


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


async def order_for_token(app: App, token: str) -> Order:
    order_id = tokens.read(app.settings, tokens.TokenKind.BUYER, token, app.now())
    if order_id is None:
        raise HTTPException(401, "This link is not valid or has expired")
    async with app.sessions() as db:
        order = await db.get(Order, order_id)
    if order is None or order.paid_at is None:
        raise HTTPException(404, "No such order")
    return order


async def buyer_order(app: AppDep, authorization: Annotated[str | None, Header()] = None) -> Order:
    return await order_for_token(app, bearer(authorization))


def _is_admin(app: App, authorization: str | None) -> bool:
    token = app.settings.admin_token
    return bool(token) and hmac.compare_digest(token.encode(), bearer(authorization).encode())


async def creator_for(app: App, handle: str, authorization: str | None) -> Creator:
    async with app.sessions() as db:
        creator: Creator | None = await db.scalar(select(Creator).where(Creator.handle == handle))
    if creator is None:
        raise HTTPException(404, "No such store")
    if app.settings.demo_mode or _is_admin(app, authorization):
        return creator
    subject = tokens.read(app.settings, tokens.TokenKind.CREATOR, bearer(authorization), app.now())
    if subject != creator.id:
        raise HTTPException(401, "Sign in to this store's console")
    return creator


async def creator_console(
    app: AppDep, handle: HandlePath, authorization: Annotated[str | None, Header()] = None
) -> Creator:
    return await creator_for(app, handle, authorization)


async def case_for_creator(
    app: AppDep, case_id: IdPath, authorization: Annotated[str | None, Header()] = None
) -> Case:
    async with app.sessions() as db:
        case = await db.get(Case, case_id)
        creator = await db.get(Creator, case.creator_id) if case else None
    if case is None or creator is None:
        raise HTTPException(404, "No such case")
    await creator_for(app, creator.handle, authorization)
    return case


async def case_for_reader(
    app: AppDep, case_id: IdPath, authorization: Annotated[str | None, Header()] = None
) -> Case:
    """The buyer (their order link), the creator, or anyone in demo mode."""
    async with app.sessions() as db:
        case = await db.get(Case, case_id)
        creator = await db.get(Creator, case.creator_id) if case else None
    if case is None or creator is None:
        raise HTTPException(404, "No such case")
    if app.settings.demo_mode or _is_admin(app, authorization):
        return case
    token = bearer(authorization)
    if tokens.read(app.settings, tokens.TokenKind.BUYER, token, app.now()) == case.order_id:
        return case
    if tokens.read(app.settings, tokens.TokenKind.CREATOR, token, app.now()) == creator.id:
        return case
    raise HTTPException(401, "Open this case from your order link")


async def receipt_access(
    app: AppDep, order_id: IdPath, authorization: Annotated[str | None, Header()] = None
) -> Order:
    """The buyer, the creator, or anyone in demo mode."""
    async with app.sessions() as db:
        order = await db.get(Order, order_id)
    if order is None or order.paid_at is None:
        raise HTTPException(404, "No such order")
    if app.settings.demo_mode or _is_admin(app, authorization):
        return order
    token = bearer(authorization)
    if tokens.read(app.settings, tokens.TokenKind.BUYER, token, app.now()) == order.id:
        return order
    if tokens.read(app.settings, tokens.TokenKind.CREATOR, token, app.now()) == order.creator_id:
        return order
    raise HTTPException(401, "Open this receipt from your order link")


BuyerOrder = Annotated[Order, Depends(buyer_order)]
CreatorConsole = Annotated[Creator, Depends(creator_console)]
CreatorCase = Annotated[Case, Depends(case_for_creator)]
ReadableCase = Annotated[Case, Depends(case_for_reader)]
ReceiptAccess = Annotated[Order, Depends(receipt_access)]
