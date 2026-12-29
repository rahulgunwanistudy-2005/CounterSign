"use client";

import Link from "next/link";

import { Loading, Problem } from "@/components/states";
import type { Creator } from "@/lib/api";
import { useLive } from "@/lib/use-live";

export function ConsolePicker() {
  const stores = useLive<Creator[]>("/v1/stores");
  if (stores.state === "loading") return <Loading what="stores" />;
  if (stores.state === "error") return <Problem message={stores.message} retry={stores.retry} />;
  return (
    <ul className="rule-list">
      {stores.data.map((store) => (
        <li key={store.handle}>
          <Link href={`/console/${store.handle}`}>{store.name}</Link>
          <span className="quiet"> in {store.city}</span>
        </li>
      ))}
    </ul>
  );
}
