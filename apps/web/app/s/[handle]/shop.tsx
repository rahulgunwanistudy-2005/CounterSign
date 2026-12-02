"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Loaded, Problem } from "@/components/states";
import { post, type Schema, type Storefront } from "@/lib/api";
import { money } from "@/lib/format";
import { useLive } from "@/lib/use-live";

type Product = Schema["ProductView"];

const CARDS = [
  ["pm_card_visa", "Visa that works"],
  ["pm_card_visa_chargeDeclined", "Card that is declined"],
  ["pm_card_createDispute", "Card that disputes the charge"],
] as const;

function Buy({ product }: { product: Product }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paid, setPaid] = useState<Schema["PayReply"] | null>(null);

  const pay = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const session = await post<Schema["NewCheckoutReply"]>("/v1/checkouts", {
        body: { product_ids: [product.id], email: form.get("email") },
      });
      setPaid(
        await post(`/v1/checkouts/${session.session_id}/pay`, {
          body: { payment_method: form.get("card") },
        }),
      );
    } catch (problem) {
      setError((problem as Error).message);
    }
    setBusy(false);
  };

  if (paid) {
    return (
      <div className="note stack" role="status">
        <p>Paid. The buyer gets an email with the file and a confirmation link.</p>
        {paid.demo_inbox_url && <a href={paid.demo_inbox_url}>Open the email link</a>}
        <Link href={`/r/${paid.order_id}`}>See the receipt</Link>
      </div>
    );
  }
  return (
    <details>
      <summary className="button">Buy for {money(product.unit_amount, product.currency)}</summary>
      <form onSubmit={pay} style={{ marginTop: 16 }}>
        <div>
          <label htmlFor={`email-${product.id}`}>Email for the file</label>
          <input
            id={`email-${product.id}`}
            name="email"
            type="email"
            required
            autoComplete="email"
            placeholder="buyer@example.com"
          />
        </div>
        <div>
          <label htmlFor={`card-${product.id}`}>Stripe test card</label>
          <select id={`card-${product.id}`} name="card">
            {CARDS.map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </div>
        {error && <Problem message={error} />}
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Paying" : `Pay ${money(product.unit_amount, product.currency)}`}
        </button>
      </form>
    </details>
  );
}

export function Shop({ handle }: { handle: string }) {
  const shop = useLive<Storefront>(`/v1/storefronts/${encodeURIComponent(handle)}`);
  return (
    <Loaded live={shop} what="the shop">
      {(data) => (
        <div className="columns main-first">
          <div className="stack" style={{ gap: 24 }}>
            <h1>{data.name}</h1>
            <p className="lede">{data.bio}</p>
            <ul className="products">
              {data.products.map((product) => (
                <li key={product.id}>
                  <div className="row between">
                    <h2>{product.title}</h2>
                    <span className="number">{money(product.unit_amount, product.currency)}</span>
                  </div>
                  <p>{product.description}</p>
                  <Buy product={product} />
                </li>
              ))}
            </ul>
          </div>
          <aside className="stack sticky">
            <div className="panel stack">
              <h3>AI agents can buy here</h3>
              <p>This shop takes orders over ACP and MCP, and lists itself with UCP.</p>
              <Link href="/connect">How to connect an agent</Link>
            </div>
            <div className="panel stack">
              <h3>Refunds</h3>
              <p>{data.refund_policy}</p>
            </div>
          </aside>
        </div>
      )}
    </Loaded>
  );
}
