# Devpost copy

Paste each section into the matching Devpost field. Plain language, no em dashes. Numbers come from [evals/RESULTS.md](../evals/RESULTS.md); rerun `make evals` and update them if the code changes.

## Name

CounterSign

## Tagline (under 200 characters)

Seven agents check a delivered digital file against the listing it was sold with, and refund from the creator's held payout only when the file falls short. Honest sales stay final.

## Links

- Live demo: https://countersign-web-vjz6.onrender.com
- Repository: https://github.com/rahulgunwanistudy-2005/CounterSign
- Video: (the YouTube or Vimeo link)
- Architecture: https://github.com/rahulgunwanistudy-2005/CounterSign/blob/main/docs/ARCHITECTURE.md
- Measured results: https://github.com/rahulgunwanistudy-2005/CounterSign/blob/main/evals/RESULTS.md

## Inspiration

A buyer pays ₹1,499 by UPI for "50 Canva templates" and the PDF has 12 links. The store's policy says all digital sales are final. That policy cannot hold here: India's Consumer Protection (E-Commerce) Rules, 2020, Rule 6(3), say a seller may not refuse a refund when a product is "not of the characteristics or features as advertised". But refunding everyone who asks would punish the honest creators a platform like Zyrelyx exists for.

Zyrelyx already has the two pieces a fair answer needs: a "Missing a download or spotted an issue?" line on its store, and a 7 day protected hold on every creator's share through Razorpay Route. Nobody connects them. We wanted that button to end in a decision: refund when the listing's own countable promise is broken, keep the sale final when it is not, and give the creator everything else.

## What it does

When a buyer presses the button, seven agents start on durable jobs:

1. The **note reader** reads her words. They are shown, never used to decide.
2. The **hold keeper** pauses the creator's payout while the report is open.
3. The **listing reader** finds the countable promises in the listing as it was frozen at her purchase.
4. The **file inspector** opens the exact delivered file and counts what it holds: templates, presets, LUTs, fonts, pages, slides, rows, tracks and playing time. Copies, empty files and renamed files do not count.
5. The **refund rule**, fixed code with no model in it, compares the two.
6. The **writer** explains the decision in plain words.
7. The **treasurer** reverses the creator's Razorpay Route transfer while it is on hold and refunds the buyer, or puts the payout back on schedule.

The case page shows each agent's status, timing and the signed ledger entry it wrote. The buyer gets a receipt her browser verifies without trusting our server. The creator gets a console with open reports, held and released payouts, a fix upload when the buyer would rather have the missing files, and a check that runs the buyer's check on a listing before it is published. Agents get the same actions over MCP, with a key, and can never name an amount.

## How we built it

- **One process, durable steps.** FastAPI and Postgres. A report writes the case, its first four jobs and a signed ledger entry in one transaction. Workers claim jobs with `FOR UPDATE SKIP LOCKED` and a lease. The rule waits for both the listing and the file, then the writer and treasurer run. Failed steps retry with growing, random waits.
- **Only code decides money.** Every value carries its provenance in its type. The refund rule accepts only `Trusted` facts from the ledger, Razorpay, the frozen listing and the inspector, and mypy fails the build if text reaches it. A model may propose more promises, but code re-reads each quote in the listing as bought; a promise only a model found can send a case to a person, never refund.
- **An inspector that never runs a buyer's file.** Pure Python reads ZIPs (with depth, entry, size and ratio limits), PDFs and their links, Office files, CSVs, media headers, fonts, LUTs, presets and images by their real bytes.
- **Exact money.** Integer paise. A small shortfall refunds the missing share rounded up to the paisa. The refund never exceeds the creator's held share. Reversal and refund are check-then-act, so a retried job never pays twice.
- **Razorpay, used for real.** Orders and Checkout with the handler HMAC checked, Route transfers with `on_hold`, hold extension, transfer reversal, refunds, signed and deduplicated webhooks. Test keys only. Without keys, a built-in simulator with Razorpay's shapes runs inside the API and saves its state in Postgres, and every page says "Razorpay simulator".
- **A record anyone can check.** RFC 8785 canonical JSON, SHA-256 hash chain, Ed25519 signatures, Merkle checkpoints and append-only triggers, verified again in the browser by a separate TypeScript implementation.
- **Website.** Next.js with an original carbon-copy bill design (Anek Latin and IBM Plex Mono), tested with Playwright and axe.

## Challenges we ran into

- **Counting honestly.** A Word file can hold 8 resume templates on 8 pages; a deck can hold one design per slide. Counting only files would refund an honest creator. The inspector now records every reading and the rule uses the one kinder to the creator.
- **A property test found a real bug.** On a sale just over ₹10,000, delivering 9 of 11 files went to a person (the full refund was over the automatic limit) while 10 of 11 refunded automatically (the partial refund was under it). Delivering more had made an automatic refund more likely. The limit now applies to the price.
- **A simulator that forgot.** Seeded payouts failed to release with "The id provided does not exist", because the seed's simulated transfers lived in another process. The simulator now keeps its state in Postgres.
- **Reading listings.** "Bundle: 12 templates" was read as a ratio and "52 weekly pages" was missed. A labelled set found these before any judge did.

## Accomplishments that we're proud of

Measured at one commit, on one laptop, with the Razorpay simulator and no model (`make evals`):

- 30 of 30 held-out listing and file pairs decided correctly, and 52 of 52 development pairs.
- 0 wrongful refunds in 45 pairs that should not refund, and 0 missed refunds in 37 that should.
- 0 refunds caused by a hostile model in 6 attacks, and 0 of 6 injected buyer notes changed a verdict.
- 177 ms median from pressing the button to money moved, through HTTP, Postgres, the queue and the simulator.
- 12 money and ledger properties, each run up to 1,000 times, with none failing.

We wrote the evaluation sets ourselves, in real file formats, so this is not an independent test. One hostile file is not handled as we would like: a video with a forged header is believed, and that is listed under limitations.

## What we learned

The model is most useful where it is least trusted. Letting it point at quotes, then making code re-read every one, keeps its reach without giving it a vote on money. And a test that says what must always be true ("delivering more never makes a refund more likely") finds bugs that examples never would.

## What's next for CounterSign

- Run the Route path against a real Razorpay test account with a linked account.
- Measure the model-assisted listing reader on the same sets with a real model.
- An embeddable button and webhook kit, so Zyrelyx can add it to its order page in an afternoon.
- More units: course quizzes, Figma components, Notion databases.

## Built with

python, fastapi, postgresql, sqlalchemy, alembic, razorpay, razorpay-route, mcp, next.js, react, typescript, ed25519, opentelemetry, hypothesis, playwright, docker, render, supabase

## Disclosure

CounterSign is an independent hackathon project, not affiliated with Zyrelyx or Razorpay. Zyrelyx is the example platform. Stores, creators and sales are invented. Payments run in Razorpay test mode or the built-in simulator, and no real money moves. Not legal advice. Third-party libraries, fonts and design skills are credited in the README.
