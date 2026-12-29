"use client";

import {
  type Check,
  type Jwks,
  KeyRing,
  type Receipt,
  sha256Hex,
  verifyReceipt,
} from "@countersign/verify";
import { type CSSProperties, type DragEvent, useEffect, useState } from "react";

import { inr, shortHash } from "@/lib/format";

/** Runs every check in this browser. Nothing here asks the server whether the receipt is good. */
export function ReceiptCheck({ receipt, keys }: { receipt: Receipt; keys: Jwks }) {
  const [checks, setChecks] = useState<Check[]>([]);
  const [done, setDone] = useState(false);

  useEffect(() => {
    let stopped = false;
    void (async () => {
      setChecks([]);
      setDone(false);
      const ring = await KeyRing.from(keys);
      for await (const check of verifyReceipt(receipt, ring)) {
        if (stopped) return;
        setChecks((previous) => [...previous, check]);
      }
      if (!stopped) setDone(true);
    })();
    return () => {
      stopped = true;
    };
  }, [receipt, keys]);

  const failed = checks.filter((check) => !check.passed).length;
  const subject = receipt.subject;
  return (
    <div className="stack" style={{ "--gap": "1.5rem" } as CSSProperties}>
      <p style={{ fontSize: "var(--step-1)" }} role="status">
        {!done
          ? `Checking… ${checks.length} checks so far`
          : failed
            ? `${failed} of ${checks.length} checks failed. Do not trust this receipt.`
            : `All ${checks.length} checks passed in this browser.`}
      </p>
      <p className="quiet">
        Order {subject.order}: paid {inr(subject.amount)}, refunded {inr(subject.refunded)}.
        {subject.outcome ? ` Verdict: ${subject.outcome.replaceAll("_", " ")}.` : ""}{" "}
        {subject.payments === "razorpay_simulator"
          ? "Paid in the Razorpay simulator."
          : "Paid in Razorpay test mode."}
      </p>
      <ul className="checks">
        {checks.map((check) => (
          <li key={check.id}>
            <span
              className={check.passed ? "ok" : "bad"}
              aria-label={check.passed ? "Passed" : "Failed"}
            >
              {check.passed ? "✓" : "✗"}
            </span>
            <span>
              {check.label}
              <br />
              <span className="hash quiet">
                {check.detail.length > 70 ? shortHash(check.detail, 24) : check.detail}
              </span>
            </span>
          </li>
        ))}
      </ul>
      {subject.file_sha256 ? <FileMatch expected={subject.file_sha256} /> : null}
    </div>
  );
}

function FileMatch({ expected }: { expected: string }) {
  const [over, setOver] = useState(false);
  const [result, setResult] = useState<{ name: string; hash: string } | null>(null);

  async function take(file: File | undefined) {
    if (!file) return;
    const hash = await sha256Hex(new Uint8Array(await file.arrayBuffer()));
    setResult({ name: file.name, hash });
  }

  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    void take(event.dataTransfer.files[0]);
  };

  return (
    <section className="stack" aria-label="Compare your file">
      <h2 style={{ fontSize: "var(--step-2)" }}>Is this the file you got?</h2>
      <div
        className="drop"
        data-over={over ? "true" : undefined}
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
      >
        <p style={{ margin: "0 auto" }}>
          Drop the downloaded file here, or{" "}
          <label className="link-button">
            choose it
            <input
              type="file"
              style={{ position: "absolute", opacity: 0, width: 1, height: 1 }}
              onChange={(event) => void take(event.target.files?.[0])}
            />
          </label>
          . It is hashed in this browser and never uploaded.
        </p>
      </div>
      {result ? (
        <p className={result.hash === expected ? undefined : "error"} role="status">
          {result.hash === expected
            ? `${result.name} is the exact file the ledger recorded.`
            : `${result.name} is not the file the ledger recorded.`}
          <br />
          <span className="hash quiet">{result.hash}</span>
        </p>
      ) : null}
    </section>
  );
}
