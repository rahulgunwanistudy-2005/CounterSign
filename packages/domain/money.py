"""Integer paise. No floats anywhere near a balance."""

from dataclasses import dataclass

BASIS_POINTS = 10_000


def platform_fee(amount: int, fee_bps: int) -> int:
    """Platform fee, rounded half up so the creator share never exceeds its percentage."""
    if amount < 0:
        raise ValueError("amount cannot be negative")
    if not 0 <= fee_bps <= BASIS_POINTS:
        raise ValueError("fee must be between 0 and 10000 basis points")
    return (amount * fee_bps + BASIS_POINTS // 2) // BASIS_POINTS


def creator_share(amount: int, fee_bps: int) -> int:
    return amount - platform_fee(amount, fee_bps)


def share_of_refund(paid: int, refunded: int, share: int) -> int:
    """How much of the creator's share matches a cumulative refund, rounded half up."""
    if paid <= 0 or not 0 <= refunded <= paid:
        raise ValueError("refund must be between zero and the amount paid")
    if not 0 <= share <= paid:
        raise ValueError("the creator share must be between zero and the amount paid")
    return (share * refunded + paid // 2) // paid


@dataclass(frozen=True, slots=True)
class Funding:
    """Where a refund comes from. The two parts always add up to the refund."""

    from_creator: int
    from_platform: int

    @property
    def total(self) -> int:
        return self.from_creator + self.from_platform


def fund_refund(*, amount: int, paid: int, refunded: int, share: int, reversed_: int) -> Funding:
    """Pull back the creator's part of this refund, and only what has not been pulled back yet.

    The platform returns its own fee on the same share. Over a series of partial refunds the
    creator never gives back more than their share of what was refunded in total.
    """
    if amount <= 0 or refunded + amount > paid:
        raise ValueError("the refund must be positive and fit inside what was paid")
    owed = share_of_refund(paid, refunded + amount, share)
    from_creator = min(max(owed - reversed_, 0), amount, share - reversed_)
    return Funding(from_creator, amount - from_creator)


def proportional(amount: int, bps: int) -> int:
    """A share of an amount, rounded up to whole paise, never above the amount."""
    if not 0 <= bps <= BASIS_POINTS:
        raise ValueError("basis points must be between 0 and 10000")
    return min(amount, -(-amount * bps // BASIS_POINTS))


def format_inr(paise: int) -> str:
    """₹1,349.10, ₹1,499, ₹1,00,000 (Indian digit grouping)."""
    sign = "-" if paise < 0 else ""
    rupees, cents = divmod(abs(paise), 100)
    digits = str(rupees)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join([*groups, tail])
    return f"{sign}₹{digits}" + (f".{cents:02d}" if cents else "")
