# 8. The demo dispute is a second purchase

**Status:** accepted

**Problem.** Stripe's dispute test card opens the dispute right after payment, before a person could sign.

**Decision.** The dispute demo buys again. A test wallet signs the cart with AP2 first, which is how a real agent wallet would do it. The page calls it a test wallet. Its key is only trusted in demo mode.
