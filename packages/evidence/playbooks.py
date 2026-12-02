"""What evidence each Stripe dispute reason calls for.

Field names come from Stripe's Update Dispute API. Items are included by the compiler
whenever the ledger holds the facts they need.
"""

from dataclasses import dataclass
from enum import StrEnum

from packages.domain.disputes import DisputeReason
from packages.domain.entries import EntryKind


class Item(StrEnum):
    """Each value is the Stripe evidence field the item fills."""

    PRODUCT_DESCRIPTION = "product_description"
    CUSTOMER_EMAIL = "customer_email_address"
    SERVICE_DATE = "service_date"
    ACCESS_LOG = "access_activity_log"
    RECEIPT = "receipt"
    CONSENT_PROOF = "customer_signature"
    DELIVERY_PROOF = "service_documentation"
    REFUND_POLICY = "refund_policy_disclosure"
    REFUND_REFUSAL = "refund_refusal_explanation"
    DUPLICATE_EXPLANATION = "duplicate_charge_explanation"
    CANCELLATION_POLICY = "cancellation_policy_disclosure"
    CANCELLATION_REBUTTAL = "cancellation_rebuttal"
    NARRATIVE = "uncategorized_text"
    PACKET = "uncategorized_file"


# Items sent as an uploaded PDF instead of text.
FILE_ITEMS = frozenset({Item.RECEIPT, Item.CONSENT_PROOF, Item.DELIVERY_PROOF, Item.PACKET})

NEEDS: dict[Item, frozenset[EntryKind]] = {
    Item.PRODUCT_DESCRIPTION: frozenset({EntryKind.ORDER_PLACED}),
    Item.CUSTOMER_EMAIL: frozenset({EntryKind.ORDER_PLACED}),
    Item.SERVICE_DATE: frozenset({EntryKind.FILE_DELIVERED}),
    Item.ACCESS_LOG: frozenset({EntryKind.FILE_ACCESSED}),
    Item.RECEIPT: frozenset({EntryKind.PAYMENT_CAPTURED}),
    Item.CONSENT_PROOF: frozenset({EntryKind.CONSENT_RECORDED}),
    Item.DELIVERY_PROOF: frozenset({EntryKind.FILE_DELIVERED}),
    Item.REFUND_POLICY: frozenset({EntryKind.ORDER_PLACED}),
    Item.REFUND_REFUSAL: frozenset({EntryKind.FILE_ACCESSED}),
    Item.DUPLICATE_EXPLANATION: frozenset({EntryKind.ORDER_PLACED, EntryKind.PAYMENT_CAPTURED}),
    Item.CANCELLATION_POLICY: frozenset({EntryKind.ORDER_PLACED}),
    Item.CANCELLATION_REBUTTAL: frozenset({EntryKind.ORDER_PLACED}),
    Item.NARRATIVE: frozenset(),
    Item.PACKET: frozenset({EntryKind.ORDER_PLACED}),
}


@dataclass(frozen=True, slots=True)
class Playbook:
    reason: DisputeReason
    claim_to_answer: str
    items: tuple[Item, ...]


_COMMON = (
    Item.PRODUCT_DESCRIPTION,
    Item.CUSTOMER_EMAIL,
    Item.RECEIPT,
    Item.NARRATIVE,
    Item.PACKET,
)
_DELIVERY = (Item.SERVICE_DATE, Item.DELIVERY_PROOF, Item.ACCESS_LOG)

PLAYBOOKS: dict[DisputeReason, Playbook] = {
    playbook.reason: playbook
    for playbook in (
        Playbook(
            DisputeReason.FRAUDULENT,
            "The cardholder says they did not authorize the purchase.",
            (Item.CONSENT_PROOF, *_DELIVERY, *_COMMON),
        ),
        Playbook(
            DisputeReason.PRODUCT_NOT_RECEIVED,
            "The buyer says the file never arrived.",
            (*_DELIVERY, Item.CONSENT_PROOF, *_COMMON),
        ),
        Playbook(
            DisputeReason.PRODUCT_UNACCEPTABLE,
            "The buyer says the product was not as described.",
            (*_DELIVERY, Item.REFUND_POLICY, Item.REFUND_REFUSAL, *_COMMON),
        ),
        Playbook(
            DisputeReason.DUPLICATE,
            "The buyer says they were charged twice for one purchase.",
            (Item.DUPLICATE_EXPLANATION, *_DELIVERY, *_COMMON),
        ),
        Playbook(
            DisputeReason.SUBSCRIPTION_CANCELED,
            "The buyer says they were charged after canceling a subscription.",
            (Item.CANCELLATION_POLICY, Item.CANCELLATION_REBUTTAL, *_DELIVERY, *_COMMON),
        ),
        Playbook(
            DisputeReason.CREDIT_NOT_PROCESSED,
            "The buyer says a promised refund did not arrive.",
            (Item.REFUND_POLICY, Item.REFUND_REFUSAL, *_DELIVERY, *_COMMON),
        ),
        Playbook(
            DisputeReason.GENERAL,
            "The bank gave no specific reason.",
            (Item.CONSENT_PROOF, *_DELIVERY, Item.REFUND_POLICY, *_COMMON),
        ),
    )
}
