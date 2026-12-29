import type { NextConfig } from "next";

const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const development = process.env.NODE_ENV === "development";

const policy = [
  "default-src 'self'",
  // Next's hydration scripts are inline. Pages are static, so a nonce is not possible here.
  `script-src 'self' 'unsafe-inline' https://checkout.razorpay.com${development ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  `connect-src 'self' ${api} https://api.razorpay.com https://lumberjack.razorpay.com`,
  // Razorpay Checkout opens its payment sheet in a frame.
  "frame-src https://api.razorpay.com https://checkout.razorpay.com",
  "img-src 'self' data: blob: https://cdn.razorpay.com",
  "font-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  transpilePackages: ["@countersign/verify"],
  headers: () =>
    Promise.resolve([
      {
        source: "/:path*",
        headers: [
          { key: "Content-Security-Policy", value: policy },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" },
          {
            key: "Permissions-Policy",
            value:
              'camera=(), microphone=(), geolocation=(), payment=(self "https://api.razorpay.com")',
          },
        ],
      },
    ]),
};

export default config;
