"""Health, Stripe webhooks and the agent help desk over REST."""

from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from apps.api.deps import AgentOrder, AppDep
from apps.api.limits import limit
from packages.application import refunds, webhooks
from packages.storage.outbox import queue_status

router = APIRouter()


class Health(BaseModel):
    service: Literal["countersign-api"] = "countersign-api"
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ready", "unavailable"]
    jobs_waiting: int | None = None
    jobs_failed: int | None = None


class HelpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=refunds.MAX_MESSAGE)


class HelpReply(BaseModel):
    id: str
    outcome: str
    reasons: list[str]
    amount: int


@router.get("/", include_in_schema=False)
@router.get("/health", tags=["System"])
async def health() -> Health:
    return Health()


@router.get("/ready", response_model=Readiness, tags=["System"])
async def ready(app: AppDep) -> Readiness | JSONResponse:
    try:
        async with app.sessions() as db:
            await db.execute(text("SELECT 1"))
            queue = await queue_status(db, app.now())
    except (SQLAlchemyError, OSError, TimeoutError):
        return JSONResponse(Readiness(status="unavailable").model_dump(), 503)
    return Readiness(status="ready", jobs_waiting=queue.ready, jobs_failed=queue.failed)


@router.post("/webhooks/stripe", status_code=204, tags=["System"])
async def stripe_webhook(
    app: AppDep, request: Request, stripe_signature: Annotated[str, Header()] = ""
) -> None:
    if not await webhooks.receive(app, await request.body(), stripe_signature):
        raise HTTPException(400, "Signature is not valid")


@router.post("/v1/agent-requests", tags=["Agents"])
async def agent_request(
    app: AppDep,
    order: AgentOrder,
    body: HelpRequest,
    request: Request,
) -> HelpReply:
    """Ask for help with an order. The bearer token is the order token from checkout."""
    limit(request, "agent-request", per_minute=10)
    row = await refunds.handle_agent_request(app, order.id, body.message, order.agent_name)
    return HelpReply(id=row.id, outcome=row.outcome, reasons=row.reasons, amount=row.amount)
