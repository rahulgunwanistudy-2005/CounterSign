"""MCP tools for agents: a buyer's assistant, a creator's assistant or the platform's ops agent.

The same rules apply as on the web. A buyer's agent can report a problem with the buyer's order
link and read the verdict; it cannot name an amount, and its words are read, never obeyed. A
creator's agent can check a listing against its file before publishing.
"""

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel
from sqlalchemy import select
from starlette.applications import Starlette

from packages.application import cases, preflight, tokens, views
from packages.application.agents import read_listing_claims
from packages.application.app import App
from packages.domain.cases import OPEN, Remedy
from packages.listing.snapshot import Listing
from packages.storage.models import Case, Creator, Order

INSTRUCTIONS = (
    "CounterSign checks whether a digital product delivered by a creator's store matches the "
    "listing the buyer paid for. Read a listing's countable promises, report a problem with an "
    "order using the buyer's order link, and read the verdict. Refunds are decided by fixed "
    "rules and paid through Razorpay (test keys only); nothing you write can set an amount. "
    "Creators can check a listing against its file before publishing."
)


class Promise(BaseModel):
    promise: str
    quote: str
    minimum: int
    unit: str
    can_refund: bool


class ListingPromises(BaseModel):
    title: str
    price: str
    policy: str
    listing_hash: str
    promises: list[Promise]
    read_by: str


class CaseResult(BaseModel):
    case_id: str
    status: str
    open: bool
    outcome: str | None
    refund: str
    steps: list[str]
    explanation: str | None
    case_url: str


def build_mcp(app: App) -> MCPServer[Any]:
    server: MCPServer[Any] = MCPServer(
        "countersign", title="CounterSign: the listing decides", instructions=INSTRUCTIONS
    )

    @server.tool()
    async def list_stores() -> list[views.CreatorCard]:
        """Every store on this deployment."""
        return await views.creators(app)

    @server.tool()
    async def list_products(store: str) -> list[views.ProductCard]:
        """The products a store sells, by its handle (for example 'pixelpatch')."""
        found = await views.storefront(app, store)
        if found is None:
            raise ToolError("No such store")
        return found.products

    @server.tool()
    async def read_listing_promises(store: str, product: str) -> ListingPromises:
        """What a listing promises that can be counted, with the exact words it uses."""
        found = await views.product(app, store, product)
        if found is None:
            raise ToolError("No such product")
        listing = Listing(
            found.listing.title,
            found.listing.description,
            tuple(found.listing.highlights),
            found.listing.price,
            found.listing.currency,
            found.listing.category,
            found.listing.policy,
        )
        reading = await read_listing_claims(app.model, listing.fields())
        return ListingPromises(
            title=listing.title,
            price=found.listing.price_label,
            policy=listing.policy,
            listing_hash=listing.digest,
            promises=[
                Promise(
                    promise=c.label,
                    quote=c.quotes[0].text,
                    minimum=c.minimum,
                    unit=c.unit.value,
                    can_refund=c.can_refund,
                )
                for c in reading.claims
            ],
            read_by=reading.worker.name,
        )

    @server.tool()
    async def report_problem(
        order_link_token: str, note: str, remedy: str = "refund"
    ) -> CaseResult:
        """Report that a delivered file is missing or not as listed. The token is the one in
        the buyer's order link. remedy is 'refund' or 'fix' (a corrected file, if the creator
        offers fixes). The checks take a few seconds; call get_case to read the verdict."""
        order = await _order(app, order_link_token)
        try:
            chosen = Remedy(remedy)
        except ValueError as exc:
            raise ToolError("remedy must be 'refund' or 'fix'") from exc
        try:
            case = await cases.open_case(app, order.id, note[: cases.MAX_NOTE], chosen)
        except cases.CaseError as exc:
            raise ToolError(exc.message) from exc
        return await _case_result(app, case.id)

    @server.tool()
    async def get_case(order_link_token: str) -> CaseResult:
        """The latest report on the buyer's order: its steps, verdict and refund."""
        order = await _order(app, order_link_token)
        async with app.sessions() as db:
            case_id = await db.scalar(
                select(Case.id)
                .where(Case.order_id == order.id)
                .order_by(Case.opened_at.desc())
                .limit(1)
            )
        if case_id is None:
            raise ToolError("No report has been made on this order")
        return await _case_result(app, case_id)

    @server.tool()
    async def check_listing_before_publishing(store: str, product: str) -> preflight.PreflightView:
        """For creators: run the buyer's check on a listing and its file, with no money moved."""
        async with app.sessions() as db:
            creator = await db.scalar(select(Creator).where(Creator.handle == store))
        if creator is None:
            raise ToolError("No such store")
        found = await preflight.check(app, creator.id, product)
        if found is None:
            raise ToolError("No such product")
        return found

    return server


async def _order(app: App, token: str) -> Order:
    order_id = tokens.read(app.settings, tokens.TokenKind.BUYER, token, app.now())
    if order_id is None:
        raise ToolError("order_link_token is not valid or has expired")
    async with app.sessions() as db:
        order = await db.get(Order, order_id)
    if order is None or order.paid_at is None:
        raise ToolError("No paid order for this token")
    return order


async def _case_result(app: App, case_id: str) -> CaseResult:
    view = await views.case(app, case_id)
    assert view is not None
    return CaseResult(
        case_id=view.id,
        status=view.status,
        open=view.status in OPEN,
        outcome=view.verdict["outcome"] if view.verdict else None,
        refund=view.refund_label,
        steps=[f"{s.agent}: {s.status}. {s.summary}".strip() for s in view.steps],
        explanation=(view.explanation or {}).get("buyer"),
        case_url=f"{app.settings.web_url}/cases/{view.id}",
    )


def mount_path(server: MCPServer[Any], allowed_hosts: list[str]) -> Starlette:
    """Stateless JSON, so any instance can answer any request."""
    return server.streamable_http_app(
        streamable_http_path="/",
        json_response=True,
        stateless_http=True,
        max_request_body_size=262_144,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts,
            allowed_origins=[],
        ),
    )
