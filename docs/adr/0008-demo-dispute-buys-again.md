# 8. The demo dispute is a second purchase

**Status:** superseded by [ADR 13](0013-the-listing-decides.md) on Dec 29, 2026. Kept as a record of the earlier design.

**Problem.** Stripe's dispute test card opens the dispute right after payment, before a person could sign.

**Decision.** The dispute demo buys again. A test wallet signs the cart with AP2 first, which is how a real agent wallet would do it. The page calls it a test wallet. Its key is only trusted in demo mode.
