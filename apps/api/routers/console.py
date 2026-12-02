"""Read-only creator console. Public in the demo, so nothing here can act or leak."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from fastapi.responses import Response
from sqlalchemy import select

from apps.api.deps import AnyDispute, AppDep, PaidOrder
from packages.application import views
from packages.storage.models import Dispute

router = APIRouter(prefix="/v1/console", tags=["Console"])


@router.get("")
async def get_console(app: AppDep) -> views.ConsoleView:
    async with app.sessions() as db:
        return await views.console(db, app)


@router.get("/orders/{order_id}")
async def get_order(app: AppDep, order: PaidOrder) -> views.OrderView:
    async with app.sessions() as db:
        return await views.order(db, order)


@router.get("/orders/{order_id}/timeline")
async def get_timeline(app: AppDep, order: PaidOrder) -> list[views.EntryView]:
    async with app.sessions() as db:
        return await views.timeline(db, order.id)


@router.get("/disputes/{dispute_id}")
async def get_dispute(app: AppDep, dispute: AnyDispute) -> views.DisputeView:
    async with app.sessions() as db:
        return await views.dispute(db, dispute)


@router.get("/disputes/{dispute_id}/packet.pdf")
async def get_packet(app: AppDep, dispute: AnyDispute) -> Response:
    async with app.sessions() as db:
        packet = await db.scalar(select(Dispute.packet).where(Dispute.id == dispute.id))
    if packet is None:
        raise HTTPException(404, "The packet is not ready yet")
    return Response(
        packet,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{dispute.id}.pdf"'},
    )


@router.get("/traces/{trace_id}")
async def get_trace(
    app: AppDep, trace_id: Annotated[str, Path(pattern="^[0-9a-f]{32}$")]
) -> list[views.SpanView]:
    async with app.sessions() as db:
        return await views.spans(db, trace_id)
