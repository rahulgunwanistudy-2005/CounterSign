# 13. The listing decides

**Status:** accepted, Dec 29, 2026. Supersedes the agent checkout, passkey consent and Stripe dispute work in ADRs 3, 4, 8 and 11.

**Context.** Zyrelyx-style creator stores sell files with "all digital sales are final". India's Consumer Protection (E-Commerce) Rules 2020, Rule 6(3), bar a seller from refusing a refund when goods or services are "not of the characteristics or features as advertised", and Rule 2(1)(a) brings digital products into scope. A blanket no-refund policy cannot stand when the file does not match the listing, and refunding on request breaks the promise to honest creators. Zyrelyx pays creators through Razorpay with a 7 day protected hold.

**Decision.** CounterSign becomes one product: when a buyer presses "Missing a download or spotted an issue?", it compares the exact file that was delivered with the listing that was bought and decides.

1. The listing is frozen at the sale. Its canonical JSON hash goes into the signed ledger with the order, so a later edit cannot change what was promised.
2. A listing reader finds checkable claims (counts, pages, runtime). Fixed rules always run. A model may point at more quotes, but code re-reads every quote. A claim the rules cannot read on their own can send a case to the creator, never refund money.
3. An inspector counts the delivered bytes with pure Python: archives, PDFs and their links, slides, sheets, audio and video headers, fonts, LUTs and presets. It never runs an external program on a buyer's file. Copies, empty files and files whose bytes do not match their name are not counted.
4. A pure refund rule compares the two. It refunds only what it can count. Anything it cannot count goes to the creator. Honest sales stay final.
5. The refund comes out of the creator's share while it is still on hold. With Razorpay Route the hold is the transfer's `on_hold` flag, extended while a case is open, and the refund reverses the transfer first. Without Route the hold lives in our ledger, which is what a platform below Route's turnover threshold must do anyway.
6. Each step is a job on the durable queue. Reading the listing and inspecting the file run in parallel, the rule waits for both, and every step writes a signed ledger entry and a trace.

**Dropped.** Stripe, ACP, AP2, UCP, passkey consent, the shopper agent and the dispute pipeline. They answered a different question ("can a shop sell to agents?") and the reviews said two payoffs competed. The ledger, the queue, the model layer, the trusted and untrusted types, the receipt format and the browser verifier stay.

**Consequences.** One story for the video: the listing promises 50, the file has 12, the refund comes from the hold. The rule is only as good as what can be counted, so courses judged on quality, or a "premium" claim, always go to a person.
