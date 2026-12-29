# 3. A local Stripe simulator behind the real adapter

**Status:** superseded by [ADR 13](0013-the-listing-decides.md) on Dec 29, 2026. Kept as a record of the earlier design.

**Problem.** Tests need disputes, declines, outages and webhooks on demand, without keys.

**Decision.** `tools/stripe_simulator` is a separate HTTP server that speaks Stripe's API. The same adapter talks to either one; only the address changes. Product code may not import it.

**Check.** CI also runs every request against Stripe's own `stripe-mock`, and compares our evidence field names with Stripe's library.

**Cost.** The simulator is our reading of Stripe. The hosted site uses real Stripe test mode.
