# 4. Charge between two transactions

**Status:** superseded by [ADR 13](0013-the-listing-decides.md) on Dec 29, 2026. Kept as a record of the earlier design.

**Problem.** A charge cannot be part of a database transaction.

**Decision.** Transaction one claims the session and queues a recovery job. Then we charge with a key made from the order. Transaction two saves the order, file, ledger entries and jobs.

**Result.** After a crash, either the recovery job or Stripe's webhook finishes the sale. Chaos tests crash it at each point.
