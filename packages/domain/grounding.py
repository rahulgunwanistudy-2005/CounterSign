"""Turn a model's pointer into a claim only when the fixed rules can check it.

A model reads the listing and proposes promises with the exact words it relied on. Each
proposal is untrusted. It becomes a claim only if:

  1. the quote appears in the listing, letter for letter apart from spacing and case, and
  2. the number is in the quote. If the rules, reading the whole field in context, found the
     same promise inside the quote, the claim is as strong as one the rules found alone.
     Otherwise the unit came from the model, and the claim can keep a sale final or send it to
     the creator, but can never refund money.

Reading in context matters: "Each template uses 2 fonts" contains "2 fonts", which is not a
promise about the pack.

Everything else is rejected with a reason, and the reason is shown on the case.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from packages.domain.provenance import Untrusted
from packages.listing.claims import (
    Claim,
    Comparator,
    Origin,
    Quote,
    read_field,
    read_number,
    tokenize,
)
from packages.listing.units import Unit

MAX_QUOTE = 200


@dataclass(frozen=True, slots=True)
class Proposal:
    quote: str
    amount: int
    unit: Unit
    comparator: Comparator = Comparator.AT_LEAST


class Rejection(StrEnum):
    TOO_LONG = "quote_too_long"
    NOT_IN_LISTING = "quote_not_in_listing"
    NUMBER_NOT_IN_QUOTE = "number_not_in_quote"
    RULES_READ_OTHER_NUMBER = "rules_read_a_different_number"


@dataclass(frozen=True, slots=True)
class Grounded:
    proposal: Proposal
    claim: Claim | None
    rejection: Rejection | None


def ground(proposal: Untrusted[Proposal], fields: Mapping[str, str]) -> Grounded:
    p = proposal.value
    if len(p.quote) > MAX_QUOTE:
        return Grounded(p, None, Rejection.TOO_LONG)
    located = locate(p.quote, fields)
    if located is None:
        return Grounded(p, None, Rejection.NOT_IN_LISTING)
    field, start, end = located
    text = fields[field][start:end]
    quote = Quote(field, start, end, text)

    for found in read_field(field, fields[field]):
        inner = found.quotes[0]
        inside = inner.start >= start and inner.end <= end
        if inside and found.amount == p.amount and found.unit is p.unit:
            claim = Claim(
                found.unit, found.amount, found.comparator, Origin.MODEL_LOCATED, (inner,)
            )
            return Grounded(p, claim, None)
    numbers = _numbers_in(text) | _word_numbers_in(text)
    if p.amount not in numbers:
        reason = Rejection.RULES_READ_OTHER_NUMBER if numbers else Rejection.NUMBER_NOT_IN_QUOTE
        return Grounded(p, None, reason)
    claim = Claim(p.unit, p.amount, p.comparator, Origin.MODEL_MAPPED, (quote,))
    return Grounded(p, claim, None)


def locate(quote: str, fields: Mapping[str, str]) -> tuple[str, int, int] | None:
    """Find the quote in a field, ignoring case and runs of whitespace."""
    words = quote.split()
    if not words:
        return None
    pattern = re.compile(r"\s+".join(re.escape(word) for word in words), re.IGNORECASE)
    for field, text in fields.items():
        match = pattern.search(text)
        if match:
            return field, match.start(), match.end()
    return None


def _word_numbers_in(text: str) -> set[int]:
    tokens = tokenize(text)
    found: set[int] = set()
    for index in range(len(tokens)):
        number = read_number(tokens, index)
        if number is not None:
            found.add(round(number.value))
    return found


def _numbers_in(text: str) -> set[int]:
    found: set[int] = set()
    for token in tokenize(text):
        digits = token.text.rstrip("+").replace(",", "")
        if digits.isdigit():
            found.add(int(digits))
    return found
