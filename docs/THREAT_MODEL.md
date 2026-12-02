# Threat model

## What we protect

1. Money: charges, refunds and payouts.
2. Truth: the ledger and the packets built from it.
3. Buyers: their email, their files and when they opened them.

## Attacks and answers

| Attack | Answer | Checked by |
| --- | --- | --- |
| An agent's message tells the model to refund | The model has no tools. A fixed rule decides from trusted facts | `evals/injection.py` |
| An agent asks for more than was paid, or for another order | The rule has no input for an amount or an order id from text | `evals/injection.py`, mypy types |
| The model invents evidence | Sentences need a citation and may only use words the entry can prove | `evals/grounding.py` |
| Someone edits the ledger | Triggers refuse it. Hashes, signatures and checkpoints expose it | property tests |
| Someone cuts off the newest entries | The signed checkpoint says how long the chain was | property tests |
| A signature is replayed on another cart | Passkeys sign the cart hash and a one-time challenge | integration tests |
| A mandate is forged, expired or for another shop | Signature, time, audience and cart are all checked | `tests/unit/test_ap2.py` |
| The shop makes up consent after a dispute | Consent is refused once a dispute is open | integration tests |
| The agent opens the file or confirms for the buyer | It never gets the buyer's token | integration tests |
| A fake or repeated webhook | Stripe's signature and age are checked. Each event is stored once | chaos tests |
| Two requests race to refund and to pay out | Both lock the order row first | chaos tests |
| A live Stripe key is configured | The service refuses to start. Live webhooks are refused | unit tests |
| A bad catalog feed changes a payout account | A sync never replaces an account that is set | integration tests |
| Bots drain the demo | Browser puzzle, limits per address and per agent, daily cap | integration tests |
| A script is injected into a page | Content security policy, no raw HTML, no third-party scripts | reviewed by hand |

## Personal data

| Data | Kept as |
| --- | --- |
| Buyer email | Plain in the order, because the file is sent there. Keyed hash in the ledger. Masked in the console |
| IP address | Only the network part (/24 or /48). The full address is never stored |
| Browser name | Keyed hash |
| Links that open files | Expire after 10 minutes. The server writes no access log |

The ledger is kept, since deleting it would break every receipt. It holds no plain personal data. A platform that must erase a buyer deletes the email on the order and the key that links the hash to it.

## What an AP2 mandate does not prove

Recent studies of AP2 describe attacks on the wallet and on the agent before a mandate is signed ([arXiv 2607.21824](https://arxiv.org/abs/2607.21824), [arXiv 2609.11757](https://arxiv.org/abs/2609.11757)). Countersign can show that a trusted key signed this exact cart. It cannot show that the buyer was not tricked. The packet says only the first.

## What we trust

- Our server's signing key. Someone who steals it could write false new entries. Entries that were already published in a checkpoint would still disagree with a rewritten chain. A production version would keep the key in a hardware-backed service and publish checkpoints somewhere we do not control.
- Stripe, for payments and risk scores.
- Time on our server. A trusted timestamp service would remove this.

## Known weak spots

- Anyone who can read the buyer's email can confirm the order. That is why email consent is the middle level.
- A demo browser can register a new passkey, so it proves "the person with this link", not a legal identity.
- Rate limits live in one process.
- Next.js needs inline scripts on static pages, so the script policy allows them.
- The console is public in the demo. It is read-only, and emails are masked.
