import type { Metadata } from "next";

import type { CSSProperties } from "react";

import { StoreList } from "./store-list";

export const metadata: Metadata = { title: "Demo stores" };

export default function StoresPage() {
  return (
    <div className="stack" style={{ "--gap": "1.25rem" } as CSSProperties}>
      <h1>Demo stores</h1>
      <p className="lede">
        Four invented creators on an example platform. Some packs keep every promise in their
        listing and some do not. Buy one, open it, and report a problem to see the check run.
      </p>
      <StoreList />
    </div>
  );
}
