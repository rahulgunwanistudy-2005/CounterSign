"""When the creator's share is paid out.

Every sale is held for the protected period (7 days). While a buyer's report is open the hold
has no end date, so a verdict can still take the refund out of it. When the report closes
without a full refund, the original release time comes back, or the share is released at once
if that time has passed.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class HoldReason(StrEnum):
    PROTECTED_PERIOD = "protected_period"
    OPEN_REPORT = "open_report"
    RELEASE_DUE = "release_due"
    NOTHING_TO_PAY = "nothing_left_to_pay"


@dataclass(frozen=True, slots=True)
class PayoutPolicy:
    hold: timedelta = timedelta(days=7)


@dataclass(frozen=True, slots=True)
class HoldDecision:
    on_hold: bool
    until: datetime | None
    reason: HoldReason


def decide_hold(
    *,
    paid_at: datetime,
    now: datetime,
    open_report: bool,
    remaining_share: int,
    policy: PayoutPolicy,
    scale: float = 1.0,
) -> HoldDecision:
    """`scale` shortens the policy clock in demo deployments. The policy itself never changes."""
    if remaining_share <= 0:
        return HoldDecision(False, None, HoldReason.NOTHING_TO_PAY)
    if open_report:
        return HoldDecision(True, None, HoldReason.OPEN_REPORT)
    until = paid_at + policy.hold * scale
    if now < until:
        return HoldDecision(True, until, HoldReason.PROTECTED_PERIOD)
    return HoldDecision(False, until, HoldReason.RELEASE_DUE)
