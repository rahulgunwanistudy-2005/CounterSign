import "./globals.css";

import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { fonts } from "./fonts";
import { Footer, Masthead, ModeNotice } from "@/components/frame";

export const metadata: Metadata = {
  title: { default: "Countersign", template: "%s | Countersign" },
  description:
    "Sell digital files to AI agents, keep the proof that the buyer said yes, and answer chargebacks automatically.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f2f3f0" },
    { media: "(prefers-color-scheme: dark)", color: "#161a22" },
  ],
};

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={fonts}>
      <body>
        <a className="skip" href="#content">
          Skip to content
        </a>
        <ModeNotice />
        <Masthead />
        <main id="content" className="frame">
          {children}
        </main>
        <Footer />
      </body>
    </html>
  );
}
