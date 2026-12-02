import type { Metadata } from "next";

import { OrderPage } from "./order";

export const metadata: Metadata = { title: "Sale" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return <OrderPage id={(await params).id} />;
}
