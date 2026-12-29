"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

export function ReceiptLookup() {
  const router = useRouter();
  const [order, setOrder] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    router.push(`/receipt/${order.trim()}`);
  };
  return (
    <form className="stack" onSubmit={submit}>
      <div className="field">
        <label htmlFor="order">Order number</label>
        <input
          id="order"
          type="text"
          required
          pattern="ord_[A-Za-z0-9_]+"
          value={order}
          onChange={(event) => setOrder(event.target.value)}
          placeholder="ord_…"
        />
        <span className="hint">It is on the order page and in the order email.</span>
      </div>
      <button className="button" type="submit">
        Check the receipt
      </button>
    </form>
  );
}
