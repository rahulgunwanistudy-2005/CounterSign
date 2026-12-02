import type { Metadata } from "next";

import { Confirm } from "./confirm";

export const metadata: Metadata = {
  title: "Your order",
  robots: { index: false },
};

export default function Page() {
  return <Confirm />;
}
