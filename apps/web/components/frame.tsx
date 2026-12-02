"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { REPOSITORY, type Schema } from "@/lib/api";
import { useLive } from "@/lib/use-live";

const PAGES = [
  ["/demo", "Demo"],
  ["/console", "Console"],
  ["/trust", "Trust"],
  ["/connect", "Connect an agent"],
] as const;

export function ModeNotice() {
  const config = useLive<Schema["PublicConfig"]>("/v1/config");
  const simulated = config.state === "ready" && config.data.payments_simulated;
  return (
    <aside className="mode" aria-label="Payment mode">
      <div className="frame">
        <p>
          {simulated
            ? "Payments use a local stand-in for Stripe. No real money moves."
            : "Payments run in Stripe test mode. No real money moves."}
        </p>
      </div>
    </aside>
  );
}

export function Masthead() {
  const path = usePathname();
  return (
    <header className="masthead">
      <div className="frame">
        <Link className="wordmark" href="/">
          Countersign
        </Link>
        <nav aria-label="Main">
          {PAGES.map(([href, label]) => (
            <Link key={href} href={href} aria-current={path.startsWith(href) ? "page" : undefined}>
              {label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="colophon">
      <div className="frame">
        <p>
          Built for creator commerce platforms like Zyrelyx. Countersign is not affiliated with
          Zyrelyx. Shops, buyers and sales on this site are invented.
        </p>
        <p>Dispute results shown here are a Stripe test-mode simulated outcome.</p>
        <ul>
          <li>
            <a href={REPOSITORY}>Source code</a>
          </li>
          <li>
            <Link href="/trust">Verify a receipt yourself</Link>
          </li>
          <li>
            <Link href="/connect">Connect an agent</Link>
          </li>
        </ul>
      </div>
    </footer>
  );
}
