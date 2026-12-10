"""Pages anyone can read: shops, receipts, the ledger, trust data and discovery."""

from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from apps.api.deps import AppDep, CreatorByHandle, PaidOrder
from apps.api.limits import limit
from packages.application import receipts, views
from packages.llm.port import NoModel
from packages.protocols.ucp import business_profile

router = APIRouter()


class PublicConfig(BaseModel):
    payments_simulated: bool
    demo_mode: bool
    seconds_per_policy_day: float
    model_configured: bool


@router.get("/.well-known/ucp", tags=["Discovery"])
async def ucp_profile(app: AppDep, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "public, max-age=300"
    return business_profile(app.settings)


@router.get("/.well-known/countersign-keys.json", tags=["Discovery"])
async def signing_keys(app: AppDep, response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "public, max-age=300"
    return app.settings.key_ring.to_jwks()


@router.get("/v1/config", tags=["Public"])
async def config(app: AppDep) -> PublicConfig:
    return PublicConfig(
        payments_simulated=app.settings.payments_are_simulated,
        demo_mode=app.settings.demo_mode,
        seconds_per_policy_day=app.settings.seconds_per_policy_day,
        model_configured=not isinstance(app.model, NoModel),
    )


@router.get("/v1/storefronts", tags=["Public"])
async def list_storefronts(app: AppDep) -> list[views.StorefrontView]:
    async with app.sessions() as db:
        return await views.storefronts(db)


@router.get("/v1/storefronts/{handle}", tags=["Public"])
async def get_storefront(app: AppDep, creator: CreatorByHandle) -> views.StorefrontView:
    async with app.sessions() as db:
        return await views.storefront(db, creator)


@router.get("/v1/receipts/{order_id}", tags=["Public"])
async def get_receipt(app: AppDep, order: PaidOrder, request: Request) -> dict[str, Any]:
    limit(request, "receipt", per_minute=60)
    async with app.sessions() as db:
        return await receipts.build_receipt(db, app, order)


@router.get("/v1/trust", tags=["Public"])
async def get_trust(app: AppDep) -> views.TrustView:
    async with app.sessions() as db:
        return await views.trust(db, app)


@router.get("/v1/ledger/{handle}", tags=["Public"])
async def get_ledger(app: AppDep, creator: CreatorByHandle, request: Request) -> views.SkeletonView:
    limit(request, "ledger", per_minute=30)
    async with app.sessions() as db:
        return await views.skeleton(db, creator.id)
