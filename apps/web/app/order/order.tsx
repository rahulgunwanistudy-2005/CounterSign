"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type CSSProperties, type FormEvent, useEffect, useState } from "react";

import { ListingCopy } from "@/components/listing-copy";
import { Loading, Problem, Rail } from "@/components/states";
import { API, type Order, post } from "@/lib/api";
import { remember, rememberCase } from "@/lib/buyer";
import { onHashChange, useBrowser } from "@/lib/client";
import { bytes, moment, STATUS } from "@/lib/format";
import { useLive } from "@/lib/use-live";

export function OrderPage() {
  // The token lives in the fragment so it never reaches a server log.
  const token = useBrowser(() => window.location.hash.slice(1), onHashChange);
  const order = useLive<Order>(token ? "/v1/buyer/order" : null, undefined, token);

  useEffect(() => {
    if (order.state === "ready" && token) remember(order.data.id, token);
  }, [order, token]);

  if (token === "") {
    return (
      <Problem message="This order link is incomplete. Open the link from your order email or the store." />
    );
  }
  if (!token || order.state === "loading") return <Loading what="your order" />;
  if (order.state === "error") return <Problem message={order.message} retry={order.retry} />;
  return <OrderView order={order.data} token={token} />;
}

function OrderView({ order, token }: { order: Order; token: string }) {
  const delivery = order.delivery;
  const refunded = order.refunded >= order.amount;
  return (
    <div className="columns">
      <div className="stack" style={{ "--gap": "1.25rem" } as CSSProperties}>
        <p className="small quiet">
          Order {order.id} from{" "}
          <Link href={`/stores/${order.creator.handle}`}>{order.creator.name}</Link>, paid{" "}
          {moment(order.paid_at)} by {order.method?.toUpperCase() ?? "UPI"}
        </p>
        <h1>{order.product}</h1>
        <Rail simulated={order.simulated} />
        {delivery ? (
          <section className="panel stack" aria-label="Your file">
            <h2 style={{ fontSize: "var(--step-2)" }}>{delivery.filename}</h2>
            <p className="quiet small">
              {bytes(delivery.size)}, opened {delivery.opens}{" "}
              {delivery.opens === 1 ? "time" : "times"}. SHA-256{" "}
              <span className="hash">{delivery.sha256}</span>
            </p>
            {delivery.download_token ? (
              <a
                className="button"
                href={`${API}/v1/download?token=${encodeURIComponent(delivery.download_token)}`}
              >
                Download the file
              </a>
            ) : (
              <p className="quiet">
                {refunded
                  ? "This order was refunded, so the download is closed."
                  : "The download is not available."}
              </p>
            )}
          </section>
        ) : null}
        <Report order={order} token={token} />
        {order.cases.length ? (
          <section className="stack" aria-label="Reports">
            <h2 style={{ fontSize: "var(--step-2)" }}>Reports on this order</h2>
            <ul className="rule-list">
              {order.cases.map((item) => (
                <li key={item.id}>
                  <Link href={`/cases/${item.id}`}>Report from {moment(item.opened_at)}</Link>{" "}
                  <span className="state" data-tone={STATUS[item.status]?.tone}>
                    {STATUS[item.status]?.label ?? item.status}
                  </span>
                  {item.refund ? (
                    <span className="quiet"> {item.refund_label} refunded</span>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        <p>
          <Link href={`/receipt/${order.id}`}>Check this order&apos;s signed receipt</Link>
        </p>
      </div>
      <aside className="stack" aria-label="The listing you bought">
        <h2 style={{ fontSize: "var(--step-1)" }}>The listing you bought</h2>
        <ListingCopy listing={order.listing} />
      </aside>
    </div>
  );
}

function Report({ order, token }: { order: Order; token: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const [remedy, setRemedy] = useState<"refund" | "fix">("refund");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (order.open_case) {
    return (
      <p>
        Your report is being handled. <Link href={`/cases/${order.open_case}`}>Follow it here</Link>
        .
      </p>
    );
  }
  if (order.refunded >= order.amount) return null;

  async function send(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { case_id } = await post<{ case_id: string }>("/v1/buyer/reports", {
        token,
        body: { note, remedy },
      });
      rememberCase(case_id, token);
      router.push(`/cases/${case_id}`);
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <p>
        <button type="button" className="link-button" onClick={() => setOpen(true)}>
          Missing a download or spotted an issue?
        </button>
      </p>
    );
  }
  return (
    <form className="panel stack" onSubmit={send} aria-label="Report a problem">
      <div className="field">
        <label htmlFor="note">What is wrong with the file?</label>
        <textarea
          id="note"
          required
          maxLength={2000}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder="For example: the listing says 50 templates and I can only find 12."
        />
        <span className="hint">
          The creator will read this. The check itself counts the file against the listing, so you
          do not need to prove anything.
        </span>
      </div>
      {order.offers_fixes ? (
        <fieldset className="field">
          <legend>If something is missing</legend>
          <label className="choice">
            <input
              type="radio"
              name="remedy"
              checked={remedy === "refund"}
              onChange={() => setRemedy("refund")}
            />
            <span>Refund me</span>
          </label>
          <label className="choice">
            <input
              type="radio"
              name="remedy"
              checked={remedy === "fix"}
              onChange={() => setRemedy("fix")}
            />
            <span>
              Give the creator 48 hours to send a complete file, then refund if they do not
            </span>
          </label>
        </fieldset>
      ) : null}
      <div style={{ display: "flex", gap: "1rem", alignItems: "center", flexWrap: "wrap" }}>
        <button className="button" type="submit" disabled={busy}>
          {busy ? "Sending…" : "Send the report"}
        </button>
        <button type="button" className="link-button" onClick={() => setOpen(false)}>
          Cancel
        </button>
      </div>
      {error ? <p className="error">{error}</p> : null}
    </form>
  );
}
