# 14. A Razorpay simulator inside the API process

**Status:** accepted, Dec 29, 2026.

**Problem.** Judges and reviewers must be able to run the whole product with no account, and our own tests must exercise the real Razorpay client, its error handling and its webhooks. Razorpay test mode needs an account and keys that only the owner can create.

**Decision.** When no `rzp_test_` key is set, the API builds a small simulator of the Razorpay endpoints CounterSign uses (orders, payments, Route transfers with `on_hold`, reversals, refunds) and reaches it through an in-memory `httpx` transport. The production client is the same object in both modes. The simulator signs Checkout handler responses and webhooks the way Razorpay does, so signature checks run in every test. Test UPI IDs `success@razorpay` and `failure@razorpay` succeed and fail. Every page that shows a simulated payment says "Razorpay simulator". An import-linter contract stops product code from importing the simulator; only the composition root may.

**Consequences.** The simulator keeps one copy of its state in memory and saves it to a single Postgres row after every call, loading it once on first use. A restart, or the seed script running in its own process, therefore does not lose simulated payments. A payout release on the hosted demo first failed with "The id provided does not exist" because the seed's transfers lived only in the seed process; that is what led to the store. Two live processes would each hold their own copy, so the job worker runs in the API process (compose and Render do). Settings refuse any key that is not `rzp_test_`, so a live key cannot slip in.
