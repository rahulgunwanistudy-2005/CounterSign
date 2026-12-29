"""Creators, listings and their files. A listing and its file are frozen together."""

import hashlib
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from packages.application.app import App
from packages.application.ledger_writer import record
from packages.domain.entries import EntryKind
from packages.domain.ids import new_id
from packages.listing.snapshot import Listing
from packages.storage.models import Creator, Product, ProductVersion

ALL_SALES_FINAL = "All digital sales are final. Downloads start right after payment."


@dataclass(frozen=True, slots=True)
class NewProduct:
    slug: str
    listing: Listing
    filename: str
    file: bytes
    cover: str = ""


async def ensure_creator(
    db: AsyncSession,
    *,
    handle: str,
    name: str,
    bio: str,
    city: str,
    razorpay_account: str | None,
) -> Creator:
    creator = await db.scalar(select(Creator).where(Creator.handle == handle))
    if creator is None:
        creator = Creator(
            id=new_id("crt"),
            handle=handle,
            name=name,
            bio=bio,
            city=city,
            razorpay_account=razorpay_account,
        )
        db.add(creator)
        await db.flush()
    else:
        creator.razorpay_account = razorpay_account
    return creator


async def publish(db: AsyncSession, app: App, creator: Creator, item: NewProduct) -> Product:
    """Create a product, or a new version of it when the listing or file changed."""
    product = await db.scalar(
        select(Product).where(Product.creator_id == creator.id, Product.slug == item.slug)
    )
    digest = item.listing.digest
    file_sha = hashlib.sha256(item.file).hexdigest()
    if product is not None:
        current = await current_version(db, product)
        if current.listing_hash == digest and current.file_sha256 == file_sha:
            return product
    if product is None:
        product = Product(
            id=new_id("prd"),
            creator_id=creator.id,
            slug=item.slug,
            current_version=0,
            cover=item.cover,
        )
        db.add(product)
        await db.flush()
    version = await _next_version(db, product)
    db.add(
        ProductVersion(
            id=new_id("ver"),
            product_id=product.id,
            version=version,
            listing=item.listing.to_json(),
            listing_hash=digest,
            filename=item.filename,
            file_sha256=file_sha,
            file_size=len(item.file),
            file=item.file,
            fix_for_order=None,
            created_at=app.now(),
        )
    )
    product.current_version = version
    product.cover = item.cover or product.cover
    await record(
        db,
        app,
        creator_id=creator.id,
        kind=EntryKind.LISTING_PUBLISHED,
        data={
            "product": product.id,
            "version": version,
            "listing_hash": digest,
            "file_sha256": file_sha,
            "file_size": len(item.file),
        },
    )
    return product


async def _next_version(db: AsyncSession, product: Product) -> int:
    highest = await db.scalar(
        select(func.max(ProductVersion.version)).where(ProductVersion.product_id == product.id)
    )
    return (highest or 0) + 1


async def current_version(db: AsyncSession, product: Product) -> ProductVersion:
    return await db.scalar(
        select(ProductVersion).where(
            ProductVersion.product_id == product.id,
            ProductVersion.version == product.current_version,
        )
    ) or _missing(product)


def _missing(product: Product) -> ProductVersion:
    raise LookupError(f"product {product.id} has no current version")
