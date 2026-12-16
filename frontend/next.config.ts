import type { NextConfig } from "next";
import { networkInterfaces } from "node:os";

// The browser only ever talks to the web app's origin (cookies are
// SameSite=Strict): /api/* and /media/* are forwarded to FastAPI. On a single
// VPS Nginx routes them before they reach Next.js; with the web app on Cloudflare
// this rewrite does it, with API_INTERNAL_URL=https://api.<your-domain>.
const apiOrigin = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

// Development only: let a phone on the same Wi-Fi open the dev server through
// this machine's LAN address (http://<this-ip>:3000). Only this machine's own
// IPv4 addresses are listed, not whole networks. The API accepts the same
// origins in development (MV_ENV=development, app/core/config.py).
const ownAddresses = Object.values(networkInterfaces())
  .flat()
  .filter((a) => a && a.family === "IPv4" && !a.internal)
  .map((a) => a!.address);

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  allowedDevOrigins: ownAddresses,

  // The floating Next.js "N" badge (development only) sat on top of the phone
  // tab bar. Build and runtime errors are still shown.
  devIndicators: false,
  // No Cache Components / static shells: every page is rendered per request so
  // it can carry the per-request CSP nonce set in src/proxy.ts.
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${apiOrigin}/api/:path*` },
      // Candidate photos (served by Nginx from the media volume in production).
      { source: "/media/:path*", destination: `${apiOrigin}/media/:path*` },
    ];
  },
  async headers() {
    // Baseline headers. The Content-Security-Policy (with a nonce) is set per
    // request in src/proxy.ts; Nginx adds HSTS in production.
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          // Nginx added this when it fronted the site; Cloudflare Workers do not
          // by default. Browsers ignore it on plain http (local --fast runs).
          { key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" },
        ],
      },
    ];
  },
};

export default nextConfig;
