import type { NextConfig } from "next";

// In production Nginx routes /api/* straight to the FastAPI service, so the
// browser only ever talks to one origin. In development this rewrite gives the
// same single-origin setup (cookies are SameSite=Strict).
const apiOrigin = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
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
        ],
      },
    ];
  },
};

export default nextConfig;
