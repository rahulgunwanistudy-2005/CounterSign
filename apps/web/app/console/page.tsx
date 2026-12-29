import type { Metadata } from "next";

import { ConsolePicker } from "./picker";

export const metadata: Metadata = { title: "Creator console" };

export default function Page() {
  return (
    <div className="stack">
      <h1>Creator console</h1>
      <p className="lede">
        What a creator sees: sales, payouts on hold, reports and the decisions only they can make.
        In this demo every console is open, so you can play both sides.
      </p>
      <ConsolePicker />
    </div>
  );
}
