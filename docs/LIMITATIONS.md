# Limitations

- **Test mode only.** Settings refuse any Razorpay key that is not `rzp_test_`. No real money moves.
- **The simulator is not Razorpay.** Without keys, a local simulator with Razorpay's request, response and webhook shapes runs inside the API. It keeps its state in memory, so a restart forgets simulated payments, and the job worker must share its process. Every page that shows its payments says "Razorpay simulator".
- **Route in test mode is not proven on our side.** The Route path (transfer on hold, extend, reverse, refund) is built against Razorpay's documented API and tested against the simulator. It has not yet run against a real Razorpay test account, which only the account owner can create. A platform below Route's turnover threshold cannot use Route at all; then the hold lives in CounterSign's ledger and the same rules apply.
- **Only countable promises are decided.** Counts, pages, slides, rows, files and playing time. "Premium", "beginner friendly" or "high quality" always go to the creator. So do listings with no countable promise.
- **Runtime comes from the file's own header.** A video whose header claims ten hours is believed. Decoding every frame would be slow and is not done.
- **A link is counted, not opened.** A PDF of 50 distinct Canva links counts as 50 templates even if a link is broken. Checking each link would need network calls to third parties.
- **English listings.** The listing reader knows English number words, Indian digit grouping (1,00,000) and common product nouns. Listings in other languages find no promise and go to the creator.
- **The evaluation sets are ours.** Every pair and sentence was written by us, in real file formats. Real creator uploads will hold layouts and formats these sets do not. The development set guided the reader; the held-out set is the honest number. See [RESULTS.md](../evals/RESULTS.md).
- **No model was measured.** The model path (proposals that code re-reads, and a checked writer) is built and tested with fakes and a hostile fake. Results with a real model are not claimed.
- **Measured on one laptop.** Latency in [RESULTS.md](../evals/RESULTS.md) is in-process with the simulator. Razorpay test mode and a hosted database add network time.
- **Not legal advice.** The rule follows the plain reading of the E-Commerce Rules, 2020, Rule 6(3), for countable promises. It is not a legal opinion, and a platform should check its own position.
- **Invented stores.** Creators, products and sales are made up. Zyrelyx is the example platform; CounterSign is not affiliated with it or with Razorpay.
- **One process holds rate limits.**
