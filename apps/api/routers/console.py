"""The creator's console: sales, holds, reports, and the two decisions a creator can make."""

from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from apps.api.deps import AppDep, CreatorCase, CreatorConsole
from apps.api.limits import limit
from packages.application import cases, preflight, views

router = APIRouter(prefix="/v1/console", tags=["Console"])
MAX_FIX = 50 * 1024 * 1024


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["refund", "keep_final"]
    note: str = Field(default="", max_length=1000)


class FixReply(BaseModel):
    passed: bool
    outcome: str
    status: str


@router.get("/{handle}")
async def console(app: AppDep, creator: CreatorConsole) -> views.ConsoleView:
    found = await views.console(app, creator.handle)
    assert found is not None
    return found


@router.get("/{handle}/products/{slug}/check")
async def check_listing(app: AppDep, creator: CreatorConsole, slug: str) -> preflight.PreflightView:
    """Run the buyer's check on a listing and its file before any buyer has to."""
    found = await preflight.check(app, creator.id, slug)
    if found is None:
        raise HTTPException(404, "No such product")
    return found


@router.post("/cases/{case_id}/decision")
async def decide(
    app: AppDep, case: CreatorCase, body: Decision, request: Request
) -> views.CaseView:
    limit(request, "decision", per_minute=20)
    try:
        await cases.creator_decides(app, case.id, refund=body.action == "refund", note=body.note)
    except cases.CaseError as exc:
        raise HTTPException(exc.status, exc.message) from exc
    view = await views.case(app, case.id)
    assert view is not None
    return view


@router.post("/cases/{case_id}/fix")
async def fix(
    app: AppDep,
    case: CreatorCase,
    request: Request,
    file: Annotated[UploadFile, File()],
    filename: Annotated[str, Form(max_length=200)] = "",
) -> FixReply:
    limit(request, "fix", per_minute=10)
    content = await file.read(MAX_FIX + 1)
    if len(content) > MAX_FIX:
        raise HTTPException(413, "The corrected file must be 50 MB or smaller")
    try:
        result = await cases.submit_fix(
            app, case.id, filename or file.filename or "fixed.zip", content
        )
    except cases.CaseError as exc:
        raise HTTPException(exc.status, exc.message) from exc
    view = await views.case(app, case.id)
    assert view is not None
    return FixReply(passed=result.passed, outcome=result.verdict.outcome.value, status=view.status)
