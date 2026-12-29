"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";

import { type CheckoutStarted, post } from "@/lib/api";
import { inr } from "@/lib/format";
import type { PaymentResult } from "@/lib/razorpay";

/**
 * Stands in for Razorpay Checkout when no test keys are set. It talks to the built-in Razorpay
 * simulator, which signs the result the same way Razorpay does.
 */
export function SimulatedSheet({
  order,
  onClose,
  onPaid,
}: {
  order: CheckoutStarted;
  onClose: () => void;
  onPaid: (result: PaymentResult) => Promise<void>;
}) {
  const [vpa, setVpa] = useState("success@razorpay");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);

  useEffect(() => {
    field.current?.focus();
    const close = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [onClose]);

  async function pay(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await post<PaymentResult>("/sim/razorpay/pay", {
        body: { order_id: order.razorpay_order_id, vpa },
      });
      await onPaid(result);
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
    }
  }

  return (
    <div
      className="sheet-backdrop"
      onClick={(event) => event.target === event.currentTarget && onClose()}
    >
      <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title">
        <div className="sheet-head">
          <div id="sheet-title" style={{ fontWeight: 700 }}>
            Razorpay simulator
          </div>
          <div className="small">
            {order.creator}: {order.product}
          </div>
        </div>
        <form className="sheet-body" onSubmit={pay}>
          <span className="price" style={{ fontSize: "var(--step-3)" }}>
            {inr(order.amount)}
          </span>
          <div className="field">
            <label htmlFor="vpa">UPI ID</label>
            <input
              id="vpa"
              ref={field}
              type="text"
              value={vpa}
              onChange={(event) => setVpa(event.target.value)}
              autoComplete="off"
            />
            <span className="hint">
              success@razorpay pays. failure@razorpay is declined, as on Razorpay test mode.
            </span>
          </div>
          <button className="button" type="submit" disabled={busy}>
            {busy ? "Waiting for the UPI app…" : `Pay ${inr(order.amount)}`}
          </button>
          {error ? <p className="error">{error}</p> : null}
          <button type="button" className="link-button" onClick={onClose}>
            Cancel payment
          </button>
          <p className="small quiet">
            No real payment. This is a local simulator of the Razorpay API.
          </p>
        </form>
      </div>
    </div>
  );
}
