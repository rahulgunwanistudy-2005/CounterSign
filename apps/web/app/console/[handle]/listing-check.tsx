"use client";

import { useState } from "react";

import { get, type Preflight, type ProductCard } from "@/lib/api";
import { describe, REASONS } from "@/lib/format";
import type { Claim, ClaimResult } from "@/lib/verdict";

export function ListingCheck({ handle, product }: { handle: string; product: ProductCard }) {
  const [result, setResult] = useState<Preflight | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setResult(await get<Preflight>(`/v1/console/${handle}/products/${product.slug}/check`));
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const results = (result?.results ?? []) as unknown as ClaimResult[];
  const claims = (result?.claims ?? []) as unknown as Claim[];
  return (
    <li className="stack" style={{ display: "grid", gap: "0.5rem" }}>
      <div
        style={{ display: "flex", justifyContent: "space-between", gap: "1rem", flexWrap: "wrap" }}
      >
        <span>
          <strong>{product.title}</strong> <span className="quiet">{product.price_label}</span>
        </span>
        <button type="button" className="button secondary" onClick={run} disabled={busy}>
          {busy ? "Checking…" : "Check this listing"}
        </button>
      </div>
      {error ? <p className="error">{error}</p> : null}
      {result ? (
        <div>
          <p>
            {result.outcome === "matches_listing"
              ? "The file keeps every promise in the listing."
              : result.outcome === "refund_owed"
                ? "A buyer who reports this would be refunded."
                : "A report on this listing would come to you to decide."}{" "}
            <span className="quiet">
              {result.reasons.map((reason) => REASONS[reason] ?? reason).join("; ")}.
            </span>
          </p>
          <ul>
            {results.map((item) => (
              <li key={item.claim.unit}>
                Promises {item.claim.label}; the file has{" "}
                {item.status === "not_checkable"
                  ? "an amount that could not be measured"
                  : describe(item.claim.unit, item.delivered)}
                .
              </li>
            ))}
            {!claims.length ? <li>The listing makes no promise that can be counted.</li> : null}
          </ul>
          <p className="small quiet">Read by {result.read_by}.</p>
        </div>
      ) : null}
    </li>
  );
}
