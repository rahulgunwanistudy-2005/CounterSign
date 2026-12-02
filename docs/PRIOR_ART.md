# Prior art

We checked these on Dec 2, 2026.

| Product or standard | What it does well | What Countersign adds |
| --- | --- | --- |
| [Stripe Smart Disputes](https://docs.stripe.com/disputes/smart-disputes) | Builds and sends packets for eligible card disputes from Stripe's own, transaction and cardholder data. Draws on a huge network | Proof Stripe cannot see: the buyer signing this cart, the exact file sent, and when it was opened. Use both |
| [Stripe agentic commerce](https://stripe.com/blog/developing-an-open-standard-for-agentic-commerce) | Co-wrote ACP, runs payments for agents | What happens after the sale: evidence and payout timing |
| [Shopify Agentic Storefronts](https://shopify.com/news/agentic-commerce-momentum) | Puts merchants inside ChatGPT, Copilot, Google and others, at great scale | A route for creator platforms that sell files. We are not listed inside those assistants |
| [Chargeflow](https://www.chargeflow.io/) | Full dispute automation across processors, with a large evidence network and clear writing on agent disputes | Evidence made at the moment of sale, not gathered later. A receipt the buyer can check. Payout timing tied to proof |
| [ACP](https://www.agenticcommerce.dev/), [UCP](https://ucp.dev/), [MCP](https://modelcontextprotocol.io/) | Let agents find, read and buy | We implement them. Their records do not reach a dispute on their own |
| [AP2](https://ap2-protocol.org/) | Signed mandates that show what a buyer allowed | We verify the checkout mandate, bind it to the cart and put it in the packet |

We found no product that ties consent, file delivery, dispute evidence and payout timing into one chain the buyer can check. We may have missed one.
