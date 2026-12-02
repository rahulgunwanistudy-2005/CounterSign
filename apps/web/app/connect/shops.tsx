"use client";

import Link from "next/link";

import { Loaded } from "@/components/states";
import type { Storefront } from "@/lib/api";
import { useLive } from "@/lib/use-live";

export function Shops() {
  const shops = useLive<Storefront[]>("/v1/storefronts");
  return (
    <Loaded live={shops} what="shops">
      {(data) => (
        <ul className="stack">
          {data.map((shop) => (
            <li key={shop.handle}>
              <Link href={`/s/${shop.handle}`}>{shop.name}</Link>
              <p className="quiet">{shop.bio}</p>
            </li>
          ))}
        </ul>
      )}
    </Loaded>
  );
}
