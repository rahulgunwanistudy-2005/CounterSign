import type { Metadata } from "next";

import { ConsolePage } from "./console";

export const metadata: Metadata = {
  title: "Console",
  description: "Sales, proof, payouts and disputes for the demo shops.",
};

export default function Page() {
  return <ConsolePage />;
}
