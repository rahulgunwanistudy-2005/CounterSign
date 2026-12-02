"use client";

import { KeyRing, verifyReceipt, type Check, type Jwks, type Receipt } from "@countersign/verify";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { describe, METHOD, money, short, time } from "@/lib/format";

const REVEAL_MS = 1100;

interface Row {
  id: string;
  seq?: number;
  text: string;
  hash: string;
}

function rows(receipt: Receipt): Row[] {
  const entries = receipt.entries.map((entry) => {
    const payload = JSON.parse(entry.payload_jcs) as {
      kind: string;
      data: Record<string, unknown>;
    };
    const full = describe({ seq: entry.seq, at: "", entry_hash: entry.entry_hash, ...payload });
    return {
      id: `entry-${entry.seq}`,
      seq: entry.seq,
      // The reasons behind a payout time are in the console. A receipt only needs the time.
      text: payload.kind === "payout.hold_decided" ? full.split(":")[0]! : full,
      hash: entry.entry_hash,
    };
  });
  const { consent, checkpoint } = receipt;
  return [
    { id: "receipt", text: "The whole receipt is signed", hash: receipt.signature },
    { id: "cart", text: "The cart has not changed", hash: receipt.cart_hash },
    ...entries,
    ...(consent ? [{ id: "consent", text: "The consent proof matches the ledger", hash: "" }] : []),
    ...(consent?.method === "passkey"
      ? [{ id: "passkey", text: "A passkey signed this exact cart", hash: "" }]
      : []),
    ...(checkpoint
      ? [{ id: "checkpoint", text: "The published checkpoint is signed", hash: checkpoint.root }]
      : []),
  ];
}

/** The same receipt with the price changed, as a forger would. */
function forge(receipt: Receipt): Receipt {
  const copy = structuredClone(receipt);
  copy.cart.total += 100;
  copy.order.amount += 100;
  return copy;
}

function Seal({ stamping }: { stamping: boolean }) {
  return (
    <svg
      className={stamping ? "seal stamping" : "seal"}
      viewBox="0 0 120 120"
      fill="none"
      stroke="currentColor"
      role="img"
      aria-label="Seal: verified"
    >
      <g transform="rotate(-8 60 60)">
        <circle cx="60" cy="60" r="56" strokeWidth="2" />
        <circle cx="60" cy="60" r="52" strokeWidth="1" />
        <circle cx="60" cy="60" r="34" strokeWidth="1" />
        <path d="M45 61l10 10 21-23" strokeWidth="4" strokeLinecap="square" />
        <path id="seal-text" d="M60 60m-41 0a41 41 0 1 1 82 0a41 41 0 1 1 -82 0" stroke="none" />
        <text
          fill="currentColor"
          stroke="none"
          fontFamily="var(--ui)"
          fontSize="10"
          fontWeight="600"
          textLength="252"
        >
          <textPath href="#seal-text">Countersign. Checked in your browser.</textPath>
        </text>
      </g>
    </svg>
  );
}

export function ReceiptCheck({
  receipt,
  keys,
  title,
  automatic = false,
  children,
}: {
  receipt: Receipt;
  keys: Jwks;
  title: string;
  automatic?: boolean;
  children?: ReactNode;
}) {
  const [shown, setShown] = useState(receipt);
  const [checks, setChecks] = useState<Map<string, Check>>(new Map());
  const [running, setRunning] = useState(false);
  const run = useRef(0);

  const verify = useCallback(
    async (target: Receipt) => {
      const mine = ++run.current;
      const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      setShown(target);
      setChecks(new Map());
      setRunning(true);
      const pause = still ? 0 : REVEAL_MS / rows(target).length;
      let done = new Map<string, Check>();
      for await (const check of verifyReceipt(target, await KeyRing.from(keys))) {
        if (pause) await new Promise((resolve) => setTimeout(resolve, pause));
        if (mine !== run.current) return;
        done = new Map(done).set(check.id, check);
        setChecks(done);
      }
      setRunning(false);
    },
    [keys],
  );

  useEffect(() => {
    if (!automatic) return;
    const timer = setTimeout(() => void verify(receipt), 300);
    const runs = run;
    return () => {
      clearTimeout(timer);
      runs.current += 1;
    };
  }, [automatic, receipt, verify]);

  const list = rows(shown);
  const finished = checks.size === list.length && !running;
  const failed = [...checks.values()].filter((check) => !check.passed);
  const passed = finished && failed.length === 0;
  const forged = shown !== receipt;
  const { order, consent } = shown;

  return (
    <article className="document">
      <header className="stack">
        <h2>{title}</h2>
        <span className="hash">{order.id}</span>
        <dl className="facts">
          <div>
            <dt>Total</dt>
            <dd>{money(order.amount, order.currency)}</dd>
          </div>
          <div>
            <dt>Paid</dt>
            <dd suppressHydrationWarning>{time(order.paid_at)}</dd>
          </div>
          <div>
            <dt>Consent</dt>
            <dd>
              {consent ? `Signed by ${METHOD[consent.method] ?? consent.method}` : "None yet"}
            </dd>
          </div>
        </dl>
      </header>
      <section className="outcome" aria-label="Result">
        <div>
          <p
            className={`result ${finished ? (passed ? "passed" : "failed") : ""}`}
            role="status"
            data-testid="result"
          >
            {finished
              ? passed
                ? `All ${list.length} checks passed`
                : `${failed.length} of ${list.length} checks failed`
              : running
                ? "Checking in your browser"
                : "Not checked yet"}
          </p>
          <div className="row">
            <button
              type="button"
              className={finished ? undefined : "primary"}
              disabled={running}
              onClick={() => void verify(receipt)}
            >
              {finished ? "Verify again" : "Verify"}
            </button>
            <button type="button" disabled={running} onClick={() => void verify(forge(receipt))}>
              Raise the price by $1 and verify
            </button>
          </div>
          <p className="small quiet">
            {forged
              ? "You are looking at a changed copy. The real receipt is untouched."
              : "The check runs on this device and calls no server."}
          </p>
        </div>
        {passed && <Seal stamping />}
      </section>
      <ol className="ledger">
        {list.map((row) => {
          const check = checks.get(row.id);
          const state = check && (check.passed ? "passed" : "failed");
          return (
            <li key={row.id}>
              <span className="seq">{row.seq ?? ""}</span>
              <div className="body">
                <div className="line">
                  <span>{row.text}</span>
                  <span className={`verdict ${state ?? ""}`}>
                    {state === "passed"
                      ? "✓ Checked"
                      : state === "failed"
                        ? "✗ Failed"
                        : "Not checked"}
                  </span>
                </div>
                {state === "failed" && check && row.seq ? (
                  <p className="small">{check.detail}</p>
                ) : (
                  row.hash && <span className="hash">{short(row.hash)}</span>
                )}
              </div>
            </li>
          );
        })}
      </ol>
      {children}
    </article>
  );
}
