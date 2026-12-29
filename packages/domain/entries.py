"""Every kind of fact the ledger can hold."""

from enum import StrEnum


class EntryKind(StrEnum):
    LISTING_PUBLISHED = "listing.published"
    ORDER_PLACED = "order.placed"
    PAYMENT_CAPTURED = "payment.captured"
    FILE_DELIVERED = "file.delivered"
    FILE_ACCESSED = "file.accessed"
    PAYOUT_HELD = "payout.held"
    PAYOUT_HOLD_EXTENDED = "payout.hold_extended"
    PAYOUT_HOLD_RESTORED = "payout.hold_restored"
    PAYOUT_RELEASED = "payout.released"
    PAYOUT_REVERSED = "payout.reversed"
    REFUND_ISSUED = "refund.issued"
    CASE_OPENED = "case.opened"
    CASE_NOTE_READ = "case.note_read"
    CASE_CLAIMS_READ = "case.claims_read"
    CASE_FILE_INSPECTED = "case.file_inspected"
    CASE_DECIDED = "case.decided"
    CASE_EXPLAINED = "case.explained"
    CASE_FIX_DELIVERED = "case.fix_delivered"
    CASE_CREATOR_DECIDED = "case.creator_decided"
    CASE_CLOSED = "case.closed"
