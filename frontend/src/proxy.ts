import { NextResponse, type NextRequest } from "next/server";

/**
 * Runs before every page request:
 *
 * 1. Content-Security-Policy with a fresh nonce. Next.js reads the nonce from
 *    the request's CSP header while rendering and stamps it on its own
 *    scripts; any other inline or injected script is refused by the browser.
 *    'strict-dynamic' lets those trusted scripts load further scripts (the
 *    page chunks, and Turnstile when it is configured).
 * 2. An optimistic redirect to /login for the signed-in areas. This is NOT an
 *    authorization check: the API authorizes every request itself.
 */
export function proxy(request: NextRequest) {
  const nonce = btoa(crypto.randomUUID());
  const csp = contentSecurityPolicy(nonce);

  const { pathname } = request.nextUrl;
  const needsSession = pathname.startsWith("/admin") || pathname.startsWith("/elcom");
  const response =
    needsSession && !request.cookies.has("mv_session")
      ? redirectToLogin(request)
      : NextResponse.next({
          request: { headers: withHeaders(request.headers, { "x-nonce": nonce, "Content-Security-Policy": csp }) },
        });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

function contentSecurityPolicy(nonce: string): string {
  const dev = process.env.NODE_ENV === "development";
  // `python run.py --fast` serves a production build over plain http (also to
  // phones on the LAN), where upgrading requests to https would break every
  // stylesheet and script. Real deployments sit behind TLS and keep it.
  const plainHttp = dev || process.env.MV_LOCAL_HTTP === "1";
  // Turnstile (D14a) is only contacted when a site key is configured.
  const turnstile = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ? " https://challenges.cloudflare.com" : "";
  return [
    "default-src 'self'",
    // React uses eval only in development (error overlays).
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    // Inline style attributes (bar widths, avatar sizes) carry no script.
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    "connect-src 'self'",
    `frame-src${turnstile || " 'none'"}`,
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "object-src 'none'",
    ...(plainHttp ? [] : ["upgrade-insecure-requests"]),
  ].join("; ");
}

function withHeaders(original: Headers, extra: Record<string, string>): Headers {
  const headers = new Headers(original);
  for (const [key, value] of Object.entries(extra)) headers.set(key, value);
  return headers;
}

function redirectToLogin(request: NextRequest): NextResponse {
  const login = new URL("/login", request.url);
  login.searchParams.set("next", request.nextUrl.pathname);
  return NextResponse.redirect(login);
}

export const config = {
  matcher: [
    {
      // Pages only: not the API, media or static build files.
      source: "/((?!api/|media/|_next/static|_next/image|favicon.ico).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
