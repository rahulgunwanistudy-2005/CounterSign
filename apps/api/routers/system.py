"""Health, readiness and Razorpay webhooks."""

from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from apps.api.deps import AppDep
from packages.application import webhooks
from packages.storage.outbox import queue_status

router = APIRouter()


class Health(BaseModel):
    service: Literal["countersign-api"] = "countersign-api"
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ready", "unavailable"]
    jobs_waiting: int | None = None
    jobs_failed: int | None = None
    payments: Literal["razorpay_test_mode", "razorpay_simulator"] | None = None
    model: str | None = None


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
    return Readiness(
        status="ready",
        jobs_waiting=queue.ready,
        jobs_failed=queue.failed,
        payments="razorpay_simulator" if app.rails.simulated else "razorpay_test_mode",
        model=type(app.model).__name__,
    )


@router.post("/webhooks/razorpay", status_code=204, tags=["System"])
async def razorpay_webhook(
    app: AppDep,
    request: Request,
    x_razorpay_signature: Annotated[str, Header()] = "",
    x_razorpay_event_id: Annotated[str, Header()] = "",
) -> None:
    if not await webhooks.receive(
        app, await request.body(), x_razorpay_signature, x_razorpay_event_id
    ):
        raise HTTPException(400, "Signature is not valid")


@router.get("/.well-known/countersign-keys.json", tags=["System"])
async def public_keys(app: AppDep) -> dict[str, list[dict[str, str]]]:
    """The keys that sign ledger entries, checkpoints and receipts."""
    return app.settings.key_ring.to_jwks()
