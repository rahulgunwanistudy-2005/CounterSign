"""The listing as the buyer saw it, frozen at the sale.

The hash covers the canonical JSON (RFC 8785), so the same listing always has the same hash and
any later edit has a different one. The order and its first ledger entry carry the hash.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from packages.ledger.canonical import canonicalize, sha256_hex


@dataclass(frozen=True, slots=True)
class Listing:
    title: str
    description: str
    highlights: tuple[str, ...]
    price: int
    currency: str
    category: str
    policy: str

    def fields(self) -> dict[str, str]:
        """The text a promise can come from, by field name."""
        found = {"title": self.title, "description": self.description}
        for index, line in enumerate(self.highlights):
            found[f"highlight.{index}"] = line
        return found

    def to_json(self) -> dict[str, object]:
        return {
            "title": self.title,
            "description": self.description,
            "highlights": list(self.highlights),
            "price": self.price,
            "currency": self.currency,
            "category": self.category,
            "policy": self.policy,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, object]) -> "Listing":
        highlights = data.get("highlights") or []
        assert isinstance(highlights, list)
        return cls(
            title=str(data["title"]),
            description=str(data["description"]),
            highlights=tuple(str(line) for line in highlights),
            price=int(str(data["price"])),
            currency=str(data["currency"]),
            category=str(data["category"]),
            policy=str(data["policy"]),
        )

    @property
    def digest(self) -> str:
        return listing_hash(self.to_json())


def listing_hash(data: Mapping[str, Any]) -> str:
    return sha256_hex(canonicalize(dict(data)))
