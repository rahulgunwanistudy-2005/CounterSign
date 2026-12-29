import type { CheckoutStarted } from "./api";

export interface PaymentResult {
  razorpay_payment_id: string;
  razorpay_order_id: string;
  razorpay_signature: string;
}

interface RazorpayOptions {
  key: string;
  order_id: string;
  amount: number;
  currency: string;
  name: string;
  description: string;
  prefill: { email: string };
  theme: { color: string };
  handler: (result: PaymentResult) => void;
  modal: { ondismiss: () => void };
}

declare global {
  interface Window {
    Razorpay?: new (options: RazorpayOptions) => { open: () => void };
  }
}

const SCRIPT = "https://checkout.razorpay.com/v1/checkout.js";

function load(): Promise<void> {
  if (window.Razorpay) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SCRIPT;
    script.onload = () => resolve();
    script.onerror = () =>
      reject(new Error("Razorpay Checkout did not load. Check your connection."));
    document.head.append(script);
  });
}

/** Razorpay Checkout in test mode. The handler's signature is checked by the server. */
export async function openRazorpay(
  order: CheckoutStarted,
  email: string,
  onPaid: (result: PaymentResult) => Promise<void>,
): Promise<void> {
  await load();
  await new Promise<void>((resolve, reject) => {
    const checkout = new window.Razorpay!({
      key: order.key_id,
      order_id: order.razorpay_order_id,
      amount: order.amount,
      currency: order.currency,
      name: order.creator,
      description: order.product,
      prefill: { email },
      theme: { color: "#3b3f8f" },
      handler: (result) => void onPaid(result).then(resolve, reject),
      modal: { ondismiss: () => resolve() },
    });
    checkout.open();
  });
}
