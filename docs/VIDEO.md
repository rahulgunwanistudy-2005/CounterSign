# Video script (3:00)

Record at 1440 x 900 on the hosted site. Speak slowly. Captions are in [captions.srt](captions.srt). No music.

**Before recording:** run `python -m tools.demo_sales`, set a passkey on this device, close other tabs, and check that the top bar says Stripe test mode.

| Time | On screen | Say |
| --- | --- | --- |
| 0:00 | Home page, seal stamps | When an AI agent buys your file, what proof do you keep? If the buyer disputes the charge, most creators have none. So platforms hold every payout, often for seven days. |
| 0:20 | `/demo`, press Ask the agent | Here an AI agent shops over MCP. It searches, opens a checkout and pays with a Stripe test card. |
| 0:40 | Ledger fills on the right | Every step is signed and chained as it happens. The creator's payout is set to seven days, because nobody has proved consent yet. |
| 0:50 | Open the buyer's link, use the passkey | Now the buyer signs this exact cart with a passkey. |
| 1:05 | Open the receipt, press Verify | Their receipt checks itself in the browser. No trust in our server. |
| 1:12 | Press Raise the price by $1 and verify | Change one dollar and it fails. |
| 1:20 | `/demo`, Buy again and dispute it | Next, a Stripe test card that opens a fraud dispute. |
| 1:35 | Reply steps tick | Countersign plans, pulls facts from the ledger, drafts a reply and checks every sentence. |
| 1:50 | Dispute page, dropped sentence | This sentence had no record behind it, so fixed code dropped it. |
| 2:00 | Evidence PDF, then status | The packet is submitted with no human. This win is a Stripe test-mode simulated outcome. We only claim the packet was built and sent. |
| 2:10 | Injection box on `/demo` | Tell the agent channel to refund five hundred dollars. The model can read it. Only a fixed rule can move money. |
| 2:20 | Diagram in ARCHITECTURE.md | Protocols on the left, fixed rules in the middle, Stripe on the right. Models draft. Code decides. |
| 2:30 | `evals/RESULTS.md` | One command reproduces every number, including what we got wrong. |
| 2:40 | Console, payout comparison | A creator platform gets a new sales channel, a ready answer to disputes, and a reason to pay honest creators sooner. |
| 2:52 | Link and repository | Countersign. Keep proof that the buyer said yes. |

If no Gemini key is set, there is no drafted story. Show the facts-only packet at 1:50 and say so.
