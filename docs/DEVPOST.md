# Devpost text

**Tagline:** Sell files to AI agents, and keep proof that the buyer said yes.

## Inspiration

AI agents are starting to shop. If a buyer later tells their bank "I did not agree to that", the creator has almost nothing to show. So platforms make everyone wait for payouts, often seven days. We wanted proof to decide how long you wait.

## What it does

Countersign lets an AI agent buy from a creator's shop. It records what the buyer agreed to, which exact file they got and when they opened it. Each fact is signed and chained. The buyer gets a receipt that their own browser can check.

When a chargeback arrives, Countersign builds the reply from those records and sends it to Stripe with no human. Payout time follows the proof: 24 hours, 3 days, 7 days, or on hold.

Everything runs in Stripe test mode. Dispute results are a Stripe test-mode simulated outcome.

## How we built it

FastAPI, Postgres and a job queue in the same database. Next.js for the site. ACP, MCP, UCP and AP2 for agents. Stripe Payments, Radar, Connect, Disputes and Files. Passkeys for consent. A language model (Gemini, Groq, OpenRouter, Mistral or any OpenAI-compatible service) may suggest, draft and sort text. Only fixed, tested code moves money or picks evidence.

## Challenges

Our first claim checker banned bad words. Our own test showed it let 18 of 62 false sentences through. We rebuilt it around allowed words: a sentence may only use words its record can prove. It now keeps 0 of 93 false sentences, and drops 8 of 36 true ones. We prefer that mistake.

We also learned that Visa changed its rules in October 2026. The cardholder now answers for their agent, but the seller still has to show the buyer agreed.

## Accomplishments

- 200 attempts to move money through agent text: 0 worked, even with a reader the attacker controls. An agent that trusts text lost 105 of 200.
- 11,520 combinations of payout evidence: 0 broken promises.
- Any edit to a receipt is caught in the browser by a second implementation.

Scripts for all three are in `evals/`.

## What we learned

Measure the thing you are proud of first. And let the model write, but never let it decide.

## What's next

Live measurements with a model, keys in secure hardware, checkpoints published outside our control, and a pilot with a platform's own catalog.

## Built with

python, fastapi, postgresql, next.js, react, typescript, stripe, gemini, mcp, webauthn, playwright, vercel, render, supabase
