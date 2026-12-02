"use client";

import type { Jwks, Receipt } from "@countersign/verify";
import Link from "next/link";

import { ReceiptCheck } from "@/components/receipt-check";
import { Loading, Problem } from "@/components/states";
import { API } from "@/lib/api";
import { useLive } from "@/lib/use-live";

export function ReceiptPage({ id }: { id: string }) {
  const path = `/v1/receipts/${encodeURIComponent(id)}`;
  const receipt = useLive<Receipt>(path);
  const keys = useLive<Jwks>("/.well-known/countersign-keys.json");
  return (
    <>
      <h1>Check this receipt</h1>
      <div className="columns main-first" style={{ marginTop: 32 }}>
        <div className="wide">
          {receipt.state === "ready" && keys.state === "ready" ? (
            <ReceiptCheck receipt={receipt.data} keys={keys.data} title="Signed receipt" />
          ) : receipt.state === "error" ? (
            <Problem message={receipt.message} retry={receipt.retry} />
          ) : keys.state === "error" ? (
            <Problem message={keys.message} retry={keys.retry} />
          ) : (
            <div className="document" style={{ minHeight: 720, padding: 24 }}>
              <Loading what="the receipt" />
            </div>
          )}
        </div>
        <aside className="stack">
          <p>
            Press Verify. Your browser recomputes every hash and checks every signature. Nothing is
            sent anywhere.
          </p>
          <p>
            Each numbered line is an entry in the shop&apos;s ledger. An entry includes the hash of
            the one before it, so nobody can change or remove one later without breaking the chain.
          </p>
          <p className="quiet small">
            The keys load from the same server as the receipt. If you do not want to trust it,
            compare the key with a copy you saved earlier, or{" "}
            <Link href="/trust">check it offline</Link>.
          </p>
          <p className="small">
            <a href={`${API}${path}`}>Receipt data (JSON)</a>
          </p>
        </aside>
      </div>
    </>
  );
}
