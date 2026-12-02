import type { Metadata } from "next";

import { Shop } from "./shop";

export const metadata: Metadata = { title: "Shop" };

export default async function Page({ params }: { params: Promise<{ handle: string }> }) {
  return <Shop handle={(await params).handle} />;
}
