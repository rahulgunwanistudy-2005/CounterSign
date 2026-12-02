# Platform adapter

Countersign is built for creator commerce platforms like Zyrelyx. It is not affiliated with Zyrelyx, and this adapter says nothing about how Zyrelyx works inside.

A platform connects by implementing three small ports in [ports.py](ports.py):

| Port | The platform provides | Countersign uses it to |
| --- | --- | --- |
| `CatalogSource` | Its shops and digital products | List them for agents over ACP and MCP |
| `PayoutAccount` | The connected Stripe account for a shop | Send payouts |
| `OrderSink` | A place to receive order notices | Report each sale, its proof and its payout time |

[connector.py](connector.py) moves data through the ports. The demo shops use the same path: `infra/seed` implements `CatalogSource` and `PayoutAccount`, and the seed command calls `sync_catalog`. A test implements `OrderSink`.

Two safety rules:

- A sync never replaces a payout account that is already set, so a bad catalog feed cannot redirect money.
- Order notices carry no buyer details.
