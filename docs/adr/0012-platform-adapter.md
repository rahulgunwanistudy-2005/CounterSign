# 12. Platforms connect through three small ports

**Status:** superseded by [ADR 13](0013-the-listing-decides.md) on Dec 29, 2026. Kept as a record of the earlier design.

**Decision.** A platform supplies its catalog, its payout accounts and a place to receive order notices. The demo shops load through the same code a platform would use. A sync never replaces a payout account that is already set, so a bad feed cannot redirect money.
