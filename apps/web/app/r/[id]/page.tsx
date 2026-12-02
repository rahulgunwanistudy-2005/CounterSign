import type { Metadata } from "next";

import { ReceiptPage } from "./receipt";

export const metadata: Metadata = {
  title: "Receipt",
  description: "A signed receipt you can check in your own browser.",
};

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return <ReceiptPage id={(await params).id} />;
}
