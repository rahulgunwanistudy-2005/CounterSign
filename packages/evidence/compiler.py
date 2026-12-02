"""Turns ledger facts into Stripe evidence fields. No models, no guesses."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from packages.domain.disputes import DisputeReason
from packages.domain.entries import EntryKind
from packages.domain.money import format_amount
from packages.evidence.facts import Fact, of_kind, sale_facts
from packages.evidence.playbooks import FILE_ITEMS, NEEDS, PLAYBOOKS, Item

TEXT_LIMIT = 20_000
SHORT_TEXT_LIMIT = 5_000


@dataclass(frozen=True, slots=True)
class CompiledEvidence:
    reason: DisputeReason
    text: dict[Item, str]
    files: tuple[Item, ...]
    facts: tuple[Fact, ...]
    missing: tuple[Item, ...] = field(default=())


def applicable_items(reason: DisputeReason, facts: Sequence[Fact]) -> tuple[list[Item], list[Item]]:
    """Split the playbook into items the ledger can support and items it cannot."""
    kinds = {fact.kind for fact in facts}
    supported: list[Item] = []
    missing: list[Item] = []
    for item in PLAYBOOKS[reason].items:
        (supported if NEEDS[item] <= kinds else missing).append(item)
    return supported, missing


def compile_evidence(
    reason: DisputeReason, entries: Sequence[Fact], *, buyer_email: str
) -> CompiledEvidence:
    facts = sale_facts(entries)
    supported, missing = applicable_items(reason, facts)
    text: dict[Item, str] = {}
    for item in supported:
        if item in FILE_ITEMS or item is Item.NARRATIVE:
            continue
        value = buyer_email if item is Item.CUSTOMER_EMAIL else _TEXT_BUILDERS[item](facts)
        limit = SHORT_TEXT_LIMIT if item in {Item.CUSTOMER_EMAIL, Item.SERVICE_DATE} else TEXT_LIMIT
        text[item] = value[:limit]
    return CompiledEvidence(
        reason=reason,
        text=text,
        files=tuple(item for item in supported if item in FILE_ITEMS),
        facts=tuple(facts),
        missing=tuple(missing),
    )


def _order(facts: Sequence[Fact]) -> Fact:
    return of_kind(facts, EntryKind.ORDER_PLACED)[0]


def _product_description(facts: Sequence[Fact]) -> str:
    order = _order(facts)
    lines = [
        f"{line['quantity']} x {line['title']} "
        f"({format_amount(line['unit_amount'], order.data['currency'])})"
        for line in order.data["lines"]
    ]
    return "Digital download, delivered instantly. " + "; ".join(lines) + f". {order.citation}"


def _service_date(facts: Sequence[Fact]) -> str:
    return of_kind(facts, EntryKind.FILE_DELIVERED)[0].at[:10]


def _access_log(facts: Sequence[Fact]) -> str:
    rows = [
        f"{fact.at} | network {fact.data['network']} | client {fact.data['client'][:12]} "
        f"| file sha256 {fact.data['sha256'][:16]} | {fact.citation}"
        for fact in of_kind(facts, EntryKind.FILE_ACCESSED)
    ]
    return "Every time the buyer's private link served the file:\n" + "\n".join(rows)


def _refund_policy(facts: Sequence[Fact]) -> str:
    order = _order(facts)
    return f"{order.data['refund_policy']} Shown before payment. {order.citation}"


def _refund_refusal(facts: Sequence[Fact]) -> str:
    first = of_kind(facts, EntryKind.FILE_ACCESSED)[0]
    return (
        f"{_order(facts).data['refund_policy']} "
        f"The file was opened on {first.at[:10]}. {first.citation}"
    )


def _duplicate(facts: Sequence[Fact]) -> str:
    payments = of_kind(facts, EntryKind.PAYMENT_CAPTURED)
    order = _order(facts)
    count = len(payments)
    return (
        f"This order has {count} captured payment{'' if count == 1 else 's'} "
        f"and its own cart hash {order.data['cart_hash']}. {order.citation} "
        + " ".join(payment.citation for payment in payments)
    )


def _cancellation_policy(facts: Sequence[Fact]) -> str:
    return f"This is a one-time purchase with no subscription. {_order(facts).citation}"


def _cancellation_rebuttal(facts: Sequence[Fact]) -> str:
    order = _order(facts)
    return (
        "The order is a single one-time digital purchase, so no recurring charge exists to "
        f"cancel. {order.citation}"
    )


_TEXT_BUILDERS: dict[Item, Callable[[Sequence[Fact]], str]] = {
    Item.PRODUCT_DESCRIPTION: _product_description,
    Item.SERVICE_DATE: _service_date,
    Item.ACCESS_LOG: _access_log,
    Item.REFUND_POLICY: _refund_policy,
    Item.REFUND_REFUSAL: _refund_refusal,
    Item.DUPLICATE_EXPLANATION: _duplicate,
    Item.CANCELLATION_POLICY: _cancellation_policy,
    Item.CANCELLATION_REBUTTAL: _cancellation_rebuttal,
}
