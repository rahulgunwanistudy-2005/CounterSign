import type { Metadata } from "next";

import { OrderPage } from "./order";

export const metadata: Metadata = { title: "Your order" };

export default function Page() {
  return <OrderPage />;
}
