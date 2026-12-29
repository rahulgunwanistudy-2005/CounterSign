"use client";

import Link from "next/link";

import { Loading, Problem } from "@/components/states";
import type { Creator } from "@/lib/api";
import { useLive } from "@/lib/use-live";

export function StoreList() {
  const stores = useLive<Creator[]>("/v1/stores");
  if (stores.state === "loading") return <Loading what="stores" />;
  if (stores.state === "error") return <Problem message={stores.message} retry={stores.retry} />;
  return (
    <ul className="rule-list">
      {stores.data.map((store) => (
        <li key={store.handle} style={{ display: "grid", gap: "0.25rem" }}>
          <h2 style={{ fontSize: "var(--step-2)" }}>
            <Link href={`/stores/${store.handle}`}>{store.name}</Link>
          </h2>
          <p className="quiet">
            {store.bio} {store.route ? "Paid out through Razorpay Route." : "Paid out by ledger."}
          </p>
        </li>
      ))}
    </ul>
  );
}
