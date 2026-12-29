# 9. Nothing is wiped, and the demo starts with real cases

**Status:** accepted on Dec 3, amended Dec 29, 2026 for [ADR 13](0013-the-listing-decides.md).

**Problem.** The plan asked for a nightly reset of the public demo. The ledger refuses deletes on purpose, and a reset would break every receipt already handed out.

**Decision.** Nothing is wiped. On first start, `python -m infra.seed --sales` makes real purchases and reports through the same API and simulator a buyer uses, so the console opens with refunded, final and review cases. Buyer emails are masked in the console. Old entries stay and old receipts keep verifying.

**Dropped.** The daily sample-sales job. The demo upkeep workflow now only keeps the free host awake.
