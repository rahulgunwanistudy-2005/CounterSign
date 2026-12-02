"""The buyer's private page: see the order, confirm it, get the file."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from apps.api.deps import AppDep, BuyerOrder, IdPath
from apps.api.limits import client_address, limit
from packages.application import consent, fulfillment, tokens, views
from packages.application.privacy import mask_email
from packages.storage.models import Creator, Delivery, Dispute

router = APIRouter(prefix="/v1", tags=["Buyer"])


class BuyerView(BaseModel):
    order_id: str
    creator: str
    agent: str | None
    channel: str
    buyer: str
    lines: list[views.LineView]
    amount: int
    currency: str
    status: str
    paid_at: datetime | None
    cart_hash: str
    consents: list[views.ConsentView]
    files: list[views.FileView]
    disputed: bool


class PasskeyStep(BaseModel):
    step: str
    nonce: str
    options: dict[str, Any]


class PasskeyReply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nonce: str = Field(max_length=100)
    credential: dict[str, Any]


class DownloadLink(BaseModel):
    url: str


def buyer_limit(request: Request) -> None:
    limit(request, "buyer", per_minute=40)


Limited = Depends(buyer_limit)


@router.get("/buyer/order", dependencies=[Limited])
async def get_order(app: AppDep, order: BuyerOrder) -> BuyerView:
    async with app.sessions() as db:
        view = await views.order(db, order)
        creator = await db.get_one(Creator, order.creator_id)
        disputed = await db.scalar(select(Dispute.id).where(Dispute.order_id == order.id).limit(1))
    return BuyerView(
        order_id=order.id,
        creator=creator.name,
        agent=order.agent_name,
        channel=order.channel,
        buyer=mask_email(order.buyer_email),
        lines=view.lines,
        amount=order.amount,
        currency=order.currency,
        status=order.status,
        paid_at=order.paid_at,
        cart_hash=order.cart_hash,
        consents=view.consents,
        files=view.files,
        disputed=disputed is not None,
    )


@router.post("/buyer/passkey/begin", dependencies=[Limited])
async def begin_passkey(app: AppDep, order: BuyerOrder) -> PasskeyStep:
    return PasskeyStep(**await consent.begin_passkey(app, order))


@router.post("/buyer/passkey/register", status_code=204, dependencies=[Limited])
async def register_passkey(app: AppDep, order: BuyerOrder, body: PasskeyReply) -> None:
    await consent.register_passkey(app, order, body.nonce, body.credential)


@router.post("/buyer/passkey/confirm", status_code=204, dependencies=[Limited])
async def confirm_passkey(app: AppDep, order: BuyerOrder, body: PasskeyReply) -> None:
    await consent.confirm_passkey(app, order, body.nonce, body.credential)


@router.post("/buyer/email/confirm", status_code=204, dependencies=[Limited])
async def confirm_email(app: AppDep, order: BuyerOrder) -> None:
    await consent.confirm_email(app, order)


@router.post("/buyer/files/{delivery_id}", dependencies=[Limited])
async def make_download_link(app: AppDep, order: BuyerOrder, delivery_id: IdPath) -> DownloadLink:
    async with app.sessions() as db:
        delivery = await db.get(Delivery, delivery_id)
    if delivery is None or delivery.order_id != order.id:
        raise HTTPException(404, "No such file")
    token = tokens.issue(app.settings, tokens.TokenKind.DOWNLOAD, delivery.id, app.now())
    return DownloadLink(url=f"{app.settings.api_url}/v1/files/{token}")


@router.get("/files/{token}", dependencies=[Limited])
async def download(
    app: AppDep, request: Request, token: Annotated[str, Path(max_length=400)]
) -> Response:
    found = await fulfillment.open_download(
        app,
        token,
        address=client_address(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    if found is None:
        raise HTTPException(404, "This download link expired. Ask for a new one.")
    return Response(
        found.content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{found.filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-SHA256": found.sha256,
        },
    )
