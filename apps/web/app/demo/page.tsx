import type { Metadata } from "next";

import { Demo } from "./demo";

export const metadata: Metadata = {
  title: "Demo",
  description: "Watch an AI agent buy a file, then watch the chargeback answer assemble itself.",
};

export default function Page() {
  return <Demo />;
}
