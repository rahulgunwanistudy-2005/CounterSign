"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type CSSProperties, type FormEvent, useState } from "react";

import { Loading, Problem, Rail } from "@/components/states";
import { type CheckoutStarted, post, type Product } from "@/lib/api";
import { orderLink, remember } from "@/lib/buyer";
import { bytes } from "@/lib/format";
import { openRazorpay, type PaymentResult } from "@/lib/razorpay";
import { useLive } from "@/lib/use-live";

import { SimulatedSheet } from "./simulated-sheet";

export function ProductPage({ handle, slug }: { handle: string; slug: string }) {
  const product = useLive<Product>(`/v1/stores/${handle}/products/${slug}`);
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [started, setStarted] = useState<CheckoutStarted | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (product.state === "loading") return <Loading what="the product" />;
  if (product.state === "error") return <Problem message={product.message} retry={product.retry} />;
  const { listing, creator } = product.data;

  async function finish(order: CheckoutStarted, paid: PaymentResult) {
    const { buyer_token } = await post<{ buyer_token: string }>(
      `/v1/orders/${order.order_id}/confirm`,
      {
        body: paid,
      },
    );
    remember(order.order_id, buyer_token);
    router.push(orderLink(buyer_token));
  }

  async function buy(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const order = await post<CheckoutStarted>(`/v1/stores/${handle}/products/${slug}/checkout`, {
        body: { email },
      });
      if (order.simulated) {
        setStarted(order);
      } else {
        await openRazorpay(order, email, (paid) => finish(order, paid));
      }
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="columns">
      <article className="stack" style={{ "--gap": "1.1rem" } as CSSProperties}>
        <p className="quiet small">
          <Link href={`/stores/${creator.handle}`}>{creator.name}</Link> / {listing.category}
        </p>
        <h1>{listing.title}</h1>
        <p className="lede" style={{ color: "var(--ink)" }}>
          {listing.description}
        </p>
        <ul>
          {listing.highlights.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        <p className="small quiet">
          You get {product.data.filename} ({bytes(product.data.file_size)}). {listing.policy}
        </p>
      </article>
      <aside className="panel stack" aria-label="Buy">
        <span className="price" style={{ fontSize: "var(--step-3)" }}>
          {listing.price_label}
        </span>
        <form className="stack" onSubmit={buy}>
          <div className="field">
            <label htmlFor="email">Email for the download link</label>
            <input
              id="email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.com"
            />
          </div>
          <button className="button" type="submit" disabled={busy} style={{ width: "100%" }}>
            {busy ? "Starting checkout…" : `Pay ${listing.price_label} with UPI`}
          </button>
          {error ? <p className="error">{error}</p> : null}
        </form>
        <Rail simulated={product.data.simulated_payments} />
        <p className="small quiet">
          The listing you see now is frozen with your order. If this file does not match it, the
          order page has a button to report it.
        </p>
      </aside>
      {started ? (
        <SimulatedSheet
          order={started}
          onClose={() => setStarted(null)}
          onPaid={(paid) => finish(started, paid)}
        />
      ) : null}
    </div>
  );
}
