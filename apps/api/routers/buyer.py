"""The buyer's order link: the file, and the button for when something is wrong."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from apps.api.deps import AppDep, BuyerOrder, ReadableCase, ReceiptAccess
from apps.api.limits import client_address, limit, spend_daily
from packages.application import cases, delivery, receipts, views
from packages.domain.cases import Remedy

router = APIRouter(prefix="/v1", tags=["Buyer"])


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(min_length=1, max_length=cases.MAX_NOTE)
    remedy: Literal["refund", "fix"] = "refund"


class Opened(BaseModel):
    case_id: str


@router.get("/buyer/order")
async def my_order(app: AppDep, order: BuyerOrder) -> views.OrderView:
    found = await views.order(app, order.id)
    assert found is not None
    return found


@router.get("/download", response_class=Response)
async def download(
    app: AppDep, request: Request, token: Annotated[str, Query(max_length=400)]
) -> Response:
    limit(request, "download", per_minute=30)
    found = await delivery.open_download(
        app,
        token,
        address=client_address(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    if found is None:
        raise HTTPException(404, "This download link is not valid or has expired")
    safe = "".join(ch for ch in found.filename if ch.isalnum() or ch in "._- ") or "download"
    return Response(
        found.content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe}"',
            "X-Content-SHA256": found.sha256,
            "Cache-Control": "no-store",
        },
    )


@router.post("/buyer/reports", status_code=201)
async def report(app: AppDep, order: BuyerOrder, body: Report, request: Request) -> Opened:
    """'Missing a download or spotted an issue?' The note is read, never obeyed."""
    limit(request, "report", per_minute=6)
    if not await spend_daily(app, "reports", app.settings.reports_per_day):
        raise HTTPException(429, "The demo has checked all the reports it can today.")
    try:
        case = await cases.open_case(app, order.id, body.note, Remedy(body.remedy))
    except cases.CaseError as exc:
        raise HTTPException(exc.status, exc.message) from exc
    return Opened(case_id=case.id)


@router.get("/cases/{case_id}")
async def case(app: AppDep, found: ReadableCase) -> views.CaseView:
    view = await views.case(app, found.id)
    assert view is not None
    return view


@router.get("/receipts/{order_id}")
async def receipt(app: AppDep, order_id: str, found: ReceiptAccess) -> dict[str, Any]:
    """A signed bundle the buyer (or anyone they share it with) can check offline."""
    document = await receipts.for_order(app, found.id)
    if document is None:
        raise HTTPException(404, "No paid order")
    return document
