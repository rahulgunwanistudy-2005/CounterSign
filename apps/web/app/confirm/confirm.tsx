"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { Loading, Problem } from "@/components/states";
import { get, post, type BuyerOrder, type Schema } from "@/lib/api";
import { METHOD, money, time } from "@/lib/format";
import { confirmWithPasskey } from "@/lib/passkey";

const listen = (changed: () => void) => {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
};

/** The token stays in the part of the address that browsers never send to a server. */
function useToken(): string | null {
  return useSyncExternalStore(
    listen,
    () => window.location.hash.slice(1),
    () => null,
  );
}

export function Confirm() {
  const token = useToken();
  const [order, setOrder] = useState<BuyerOrder | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async (key: string) => {
    try {
      setOrder(await get<BuyerOrder>("/v1/buyer/order", { token: key }));
    } catch (problem) {
      setError((problem as Error).message);
    }
  }, []);

  useEffect(() => {
    if (!token) return;
    const abort = new AbortController();
    get<BuyerOrder>("/v1/buyer/order", { token, signal: abort.signal }).then(
      setOrder,
      (problem) => {
        if (!abort.signal.aborted) setError((problem as Error).message);
      },
    );
    return () => abort.abort();
  }, [token]);

  if (token === "") {
    return <Problem message="Open this page from the link in your order email." />;
  }
  if (!order) return error ? <Problem message={error} /> : <Loading what="your order" />;
  const key = token!;

  const attempt = async (name: string, action: () => Promise<unknown>) => {
    setBusy(name);
    setError(null);
    try {
      await action();
      await load(key);
    } catch (problem) {
      const cancelled = (problem as Error).name === "NotAllowedError";
      setError(
        cancelled
          ? "The passkey prompt was closed. Nothing was signed. Try again when you are ready."
          : (problem as Error).message,
      );
    }
    setBusy(null);
  };

  const download = (id: string) =>
    attempt(id, async () => {
      const link = await post<Schema["DownloadLink"]>(`/v1/buyer/files/${id}`, { token: key });
      window.location.assign(link.url);
    });

  const strong = order.consents.some((consent) => consent.level === "strong");
  const any = order.consents.length > 0;

  return (
    <div className="columns main-first">
      <div className="stack" style={{ gap: 24 }}>
        <h1>{strong ? "You signed this order" : "Did you agree to this order?"}</h1>
        <p className="lede">
          {order.agent
            ? `${order.agent} bought this for ${order.buyer} from ${order.creator}.`
            : `${order.buyer} bought this from ${order.creator}.`}
        </p>
        <div className="panel">
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Item</th>
                  <th scope="col">Price</th>
                </tr>
              </thead>
              <tbody>
                {order.lines.map((line) => (
                  <tr key={line.product}>
                    <td>{line.title}</td>
                    <td className="number">
                      {money(line.unit_amount * line.quantity, order.currency)}
                    </td>
                  </tr>
                ))}
                <tr>
                  <th scope="row">Total</th>
                  <td className="number">{money(order.amount, order.currency)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        {order.disputed ? (
          <p className="note">
            This payment was disputed, so it can no longer be confirmed. Contact the shop if this is
            a mistake.
          </p>
        ) : (
          !strong && (
            <div className="stack">
              <p>
                If yes, sign it with a passkey: your fingerprint, face or screen lock. The signature
                covers exactly these items and this total.
              </p>
              <div className="row">
                <button
                  type="button"
                  className="primary"
                  disabled={busy !== null}
                  onClick={() => void attempt("passkey", () => confirmWithPasskey(key))}
                >
                  {busy === "passkey" ? "Waiting for your passkey" : "Sign with a passkey"}
                </button>
                {!any && (
                  <button
                    type="button"
                    disabled={busy !== null}
                    onClick={() =>
                      void attempt("email", () => post("/v1/buyer/email/confirm", { token: key }))
                    }
                  >
                    Confirm without a passkey
                  </button>
                )}
              </div>
              <p className="small quiet">
                If you did not agree to this, do not confirm. Reply to the shop&apos;s email for
                help.
              </p>
            </div>
          )
        )}
        {error && <Problem message={error} />}
        {any && (
          <ul className="stack" role="status">
            {order.consents.map((consent) => (
              <li key={consent.method}>
                Confirmed by {METHOD[consent.method] ?? consent.method} on{" "}
                {time(consent.verified_at)}
              </li>
            ))}
          </ul>
        )}
      </div>
      <aside className="panel stack sticky">
        <h3>Your files</h3>
        {order.files.length === 0 && (
          <p className="quiet">Preparing your file. Reload in a moment.</p>
        )}
        {order.files.map((file) => (
          <div key={file.id} className="stack wide">
            <p>{file.filename}</p>
            <button type="button" disabled={busy !== null} onClick={() => void download(file.id)}>
              Download
            </button>
            <p className="small quiet">
              Your copy&apos;s fingerprint: <span className="hash">{file.sha256}</span>
            </p>
          </div>
        ))}
        <Link href={`/r/${order.order_id}`}>See and verify your receipt</Link>
      </aside>
    </div>
  );
}
