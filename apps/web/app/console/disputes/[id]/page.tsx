import type { Metadata } from "next";

import { DisputePage } from "./dispute";

export const metadata: Metadata = { title: "Dispute" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return <DisputePage id={(await params).id} />;
}
