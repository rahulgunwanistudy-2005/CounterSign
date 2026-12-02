# Limitations

- **Test mode only.** The service refuses live Stripe keys.
- **Dispute results are a Stripe test-mode simulated outcome.** Test mode closes a dispute as won because we send the text `winning_evidence`. We claim that a packet is built and submitted. We claim nothing about what a bank would decide.
- **No real buyers.** Shops, sales and the 100-sale payout example are invented.
- **Measured on one laptop with a local Stripe simulator.** See [RESULTS.md](../evals/RESULTS.md). Speed and load are not from the hosted site.
- **The AI parts were not measured with a live model yet.** The injection test uses a reader the attacker fully controls, which is harder than a real model. Real drafts show "not run" in the results until a Gemini key is set.
- **The claim verifier drops true sentences too.** In our test set it kept 0 of 93 false sentences and 28 of 36 true ones ([script](../evals/grounding.py)). It was rewritten after its first version failed on this set, so this is a guard and not a blind test.
- **The verifier reads English only.**
- **A fingerprint is a label, not a lock.** A determined person can strip it from a PDF.
- **An opened link is not a read file.** It shows that a link only the buyer received was used.
- **Not listed inside ChatGPT or Gemini.** Any MCP client can connect. UCP checkout is limited to select merchants, so we publish the UCP profile only.
- **AP2 covers one mandate type.** A person present, one checkout. Longer mandate chains are refused.
- **Passkeys prove a device, not a name.**
- **One process holds rate limits.** More API processes would need a shared store.
- **Connect test accounts are in the United States.** Stripe limits cross-border Connect payouts for platforms in India.
- **The packet goes out in one go.** Stripe takes one submission, so a late fact cannot be added.
