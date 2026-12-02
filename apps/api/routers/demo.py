"""The guided demo: a real agent buys over MCP while the page watches the ledger."""

import asyncio
import json
import logging
import secrets
from collections.abc import AsyncIterator
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from apps.api.deps import AppDep, PaidOrder
from apps.api.limits import WORK_BITS, ProofOfWork, limit, spend_daily
from apps.shopper_agent.shopper import Errand, Shopper
from apps.shopper_agent.wallet import DemoWallet
from packages.application import checkout, fulfillment, tokens, views
from packages.application.app import App
from packages.storage.models import Order

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/demo", tags=["Demo"])

POLL_SECONDS = 0.5
STREAM_SECONDS = 300
MAX_STREAMS = 60
DEFAULT_REQUEST = "Find me a planner to get through exam season"


class Puzzle(BaseModel):
    challenge: str
    bits: int


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: Literal["purchase", "dispute"]
    request: str = Field(DEFAULT_REQUEST, max_length=200)
    challenge: str = Field(max_length=400)
    answer: str = Field(max_length=40)


_SCENARIOS = {
    "purchase": ("pm_card_visa", False),
    # This Stripe test card opens a fraud dispute right after the payment. The buyer's wallet
    # signs the cart first, which is the evidence the dispute answer relies on.
    "dispute": ("pm_card_createDispute", True),
}


def require_demo(app: App) -> None:
    if not app.settings.demo_mode:
        raise HTTPException(404, "The demo is switched off here")


@router.get("/puzzle")
async def puzzle(app: AppDep, request: Request) -> Puzzle:
    require_demo(app)
    limit(request, "puzzle", per_minute=30)
    work: ProofOfWork = request.app.state.proof_of_work
    return Puzzle(challenge=work.issue(app), bits=WORK_BITS)


@router.post("/runs")
async def run(app: AppDep, request: Request, body: RunRequest) -> StreamingResponse:
    """Server-sent events: one per agent step, then the finished order."""
    require_demo(app)
    limit(request, "demo-run", per_minute=6)
    work: ProofOfWork = request.app.state.proof_of_work
    if not work.accept(app, body.challenge, body.answer):
        raise HTTPException(400, "The puzzle answer is not valid. Reload and try again.")
    if not await spend_daily(app, "orders", app.settings.demo_orders_per_day):
        raise HTTPException(429, "The demo reached today's order limit")
    return _stream(_run(app, request.app.state.shopper, body))


async def _run(app: App, shopper: Shopper, body: RunRequest) -> AsyncIterator[str]:
    card, use_wallet = _SCENARIOS[body.scenario]
    errand = Errand(
        request=body.request,
        buyer_email=f"buyer-{secrets.token_hex(4)}@example.com",
        payment_method=card,
        use_wallet=use_wallet,
    )
    order_id, order_token = "", ""
    try:
        async for step in shopper.run(errand):
            public = dict(step.data)
            if step.tool == "complete_checkout":
                order_id, order_token = public["order_id"], public.pop("order_token")
            yield _event("step", {"tool": step.tool, "summary": step.summary, "data": public})
        if body.scenario == "dispute":
            await _open_file(app, order_id)
            yield _event(
                "step", {"tool": "buyer", "summary": "The buyer opened the file", "data": {}}
            )
        yield _event(
            "done",
            {
                "order_id": order_id,
                "order_token": order_token,
                "inbox_url": checkout.buyer_url(
                    app,
                    tokens.issue(app.settings, tokens.TokenKind.BUYER, order_id, app.now()),
                ),
            },
        )
    except Exception as exc:
        logger.warning("demo run failed (%s)", type(exc).__name__)
        yield _event("failed", {"message": "The demo agent stopped early. Try again."})


async def _open_file(app: App, order_id: str) -> None:
    async with app.sessions() as db:
        [first, *_] = await views.files(db, order_id)
    link = tokens.issue(app.settings, tokens.TokenKind.DOWNLOAD, first.id, app.now())
    await fulfillment.open_download(app, link, address=None, user_agent="demo buyer")


@router.get("/orders/{order_id}/events")
async def follow(app: AppDep, order: PaidOrder, request: Request) -> StreamingResponse:
    """Stream ledger entries for one order as they are written."""
    if request.app.state.open_streams >= MAX_STREAMS:
        raise HTTPException(503, "Too many live viewers. Refresh in a minute.")
    return _stream(_follow(app, order, request))


async def _follow(app: App, order: Order, request: Request) -> AsyncIterator[str]:
    request.app.state.open_streams += 1
    try:
        seen = 0
        for _ in range(int(STREAM_SECONDS / POLL_SECONDS)):
            async with app.sessions() as db:
                entries = await views.timeline(db, order.id, after=seen)
            for entry in entries:
                seen = entry.seq
                yield _event("entry", entry.model_dump(mode="json"))
            if not entries:
                yield ": waiting\n\n"
            await asyncio.sleep(POLL_SECONDS)
    finally:
        request.app.state.open_streams -= 1


def _event(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def _stream(events: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        events,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def build_shopper(app: App) -> Shopper:
    key = next(iter(app.settings.agent_keys), "")
    return Shopper(
        mcp_url=f"{app.settings.api_url}/mcp/",
        agent_key=key,
        merchant=app.settings.api_url,
        model=app.model,
        wallet=DemoWallet(app.settings.demo_wallet_key),
    )
