"use client";

import Link from "next/link";
import type { CSSProperties } from "react";

import { Loading, Problem } from "@/components/states";
import type { Store } from "@/lib/api";
import { useLive } from "@/lib/use-live";

export function Storefront({ handle }: { handle: string }) {
  const store = useLive<Store>(`/v1/stores/${handle}`);
  if (store.state === "loading") return <Loading what="the store" />;
  if (store.state === "error") return <Problem message={store.message} retry={store.retry} />;
  const { creator, products, policy } = store.data;
  return (
    <div className="stack" style={{ "--gap": "1rem" } as CSSProperties}>
      <p className="quiet small">
        <Link href="/stores">Demo stores</Link> / {creator.city}
      </p>
      <h1>{creator.name}</h1>
      <p className="lede">{creator.bio}</p>
      <p className="small quiet">Store policy: {policy}</p>
      <div className="shelf">
        {products.map((product) => (
          <Link
            key={product.slug}
            className="product-link"
            href={`/stores/${creator.handle}/${product.slug}`}
          >
            <div className="cover" data-cover={product.cover}>
              {product.category}
            </div>
            <h3>{product.title}</h3>
            <span className="price">{product.price_label}</span>
            <span className="quiet small">{product.highlights.join(", ")}</span>
          </Link>
        ))}
      </div>
    </div>
  );
}
