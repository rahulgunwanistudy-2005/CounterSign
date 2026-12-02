"""Integer minor-unit money. No floats anywhere near a balance."""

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


def share_of_refund(amount: int, refunded: int, transferred: int) -> int:
    """How much of a past transfer to claw back when part of the charge is refunded."""
    if not 0 <= refunded <= amount or amount <= 0:
        raise ValueError("refund must be between zero and the charged amount")
    return (transferred * refunded + amount // 2) // amount


def format_amount(amount: int, currency: str) -> str:
    return f"{amount / 100:.2f} {currency.upper()}"
