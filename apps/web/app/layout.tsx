import type { Metadata, Viewport } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { Mark } from "@/components/mark";
import { Nav } from "@/components/nav";
import { REPOSITORY } from "@/lib/api";

import { fonts } from "./fonts";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "CounterSign: the listing decides", template: "%s | CounterSign" },
  description:
    "When a buyer says a digital product is not as listed, CounterSign counts what was delivered, " +
    "checks it against the listing they paid for, and refunds from the creator's held payout only " +
    "when a promise is broken.",
};

export const viewport: Viewport = { themeColor: "#f1f3f6" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en-IN" className={fonts}>
      <body>
        <a className="skip" href="#content">
          Skip to content
        </a>
        <header className="masthead">
          <div className="masthead-inner">
            <Link className="wordmark" href="/">
              <Mark />
              CounterSign
            </Link>
            <Nav />
          </div>
        </header>
        <main id="content" className="main">
          {children}
        </main>
        <footer className="footer">
          <div className="footer-inner">
            <p>
              CounterSign is an independent hackathon project. It is not affiliated with Zyrelyx or
              Razorpay. Zyrelyx appears only as the example platform it is built for.
            </p>
            <p>
              Payments run in Razorpay test mode, or in the built-in Razorpay simulator when no test
              keys are set. No real money moves. Refund decisions follow the Consumer Protection
              (E-Commerce) Rules, 2020, Rule 6(3). This is a demonstration, not legal advice.
            </p>
            <p>
              <a href={REPOSITORY}>Source code and evaluation results</a>
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
