"""Every kind of fact the ledger can hold."""

from enum import StrEnum


class EntryKind(StrEnum):
    ORDER_PLACED = "order.placed"
    PAYMENT_CAPTURED = "payment.captured"
    CONSENT_RECORDED = "consent.recorded"
    FILE_DELIVERED = "file.delivered"
    FILE_ACCESSED = "file.accessed"
    HOLD_DECIDED = "payout.hold_decided"
    PAYOUT_RELEASED = "payout.released"
    TRANSFER_REVERSED = "payout.reversed"
    REFUND_ISSUED = "refund.issued"
    AGENT_REQUEST_DECIDED = "agent_request.decided"
    FRAUD_WARNING = "fraud_warning.received"
    DISPUTE_OPENED = "dispute.opened"
    DISPUTE_PLANNED = "dispute.planned"
    EVIDENCE_COMPILED = "dispute.evidence_compiled"
    NARRATIVE_DRAFTED = "dispute.narrative_drafted"
    CLAIMS_VERIFIED = "dispute.claims_verified"
    PACKET_RENDERED = "dispute.packet_rendered"
    PACKET_UPLOADED = "dispute.packet_uploaded"
    EVIDENCE_SUBMITTED = "dispute.evidence_submitted"
    DISPUTE_CLOSED = "dispute.closed"


# Facts about the sale itself. Only these may be cited in a dispute narrative.
SALE_FACTS = frozenset(
    {
        EntryKind.ORDER_PLACED,
        EntryKind.PAYMENT_CAPTURED,
        EntryKind.CONSENT_RECORDED,
        EntryKind.FILE_DELIVERED,
        EntryKind.FILE_ACCESSED,
        EntryKind.REFUND_ISSUED,
    }
)
