"use client";

import type { Jwks, Receipt } from "@countersign/verify";
import Link from "next/link";

import { ReceiptCheck } from "@/components/receipt-check";
import { Loading, Problem } from "@/components/states";
import { API } from "@/lib/api";
import { tokenFor } from "@/lib/buyer";
import { useBrowser } from "@/lib/client";
import { useLive } from "@/lib/use-live";

export function ReceiptPage({ order }: { order: string }) {
  // Empty string once the browser has looked and found no saved token.
  const token = useBrowser(() => tokenFor(order) ?? "");
  const receipt = useLive<Receipt>(
    token === undefined ? null : `/v1/receipts/${order}`,
    undefined,
    token || undefined,
  );
  const keys = useLive<Jwks>("/.well-known/countersign-keys.json");

  if (receipt.state === "error") return <Problem message={receipt.message} retry={receipt.retry} />;
  if (keys.state === "error") return <Problem message={keys.message} retry={keys.retry} />;
  if (receipt.state !== "ready" || keys.state !== "ready") return <Loading what="the receipt" />;

  const download = URL.createObjectURL(
    new Blob([JSON.stringify(receipt.data, null, 1)], { type: "application/json" }),
  );
  return (
    <div className="columns">
      <div className="stack">
        <h1 style={{ fontSize: "var(--step-4)" }}>Signed receipt</h1>
        <p className="quiet">
          Order <span className="hash">{order}</span>
        </p>
        <ReceiptCheck receipt={receipt.data} keys={keys.data} />
      </div>
      <aside className="panel" style={{ display: "grid", gap: "1rem", justifyItems: "start" }}>
        <p className="small">
          The keys come from{" "}
          <a href={`${API}/.well-known/countersign-keys.json`}>the published key file</a>. Changing
          any amount, entry, hash or proof in the receipt makes a check fail.
        </p>
        <a className="button secondary" href={download} download={`countersign-${order}.json`}>
          Save the receipt
        </a>
        <Link href="/receipt">Check another receipt</Link>
      </aside>
    </div>
  );
}
