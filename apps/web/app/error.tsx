"use client";

import { Problem } from "@/components/states";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return <Problem message="This page stopped working. Nothing you did was lost." retry={reset} />;
}
