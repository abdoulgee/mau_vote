import type { Metadata, Viewport } from "next";
import { Geist_Mono, Plus_Jakarta_Sans, Unbounded } from "next/font/google";

import { Providers } from "./providers";
import "./globals.css";

// Plus Jakarta Sans for the interface; Unbounded, a wide display face, for
// headings and big figures; Geist Mono for matric numbers and voting codes.
// Self-hosted by next/font at build time, so they satisfy the CSP.
const jakarta = Plus_Jakarta_Sans({
  variable: "--font-jakarta",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

const unbounded = Unbounded({
  variable: "--font-unbounded",
  subsets: ["latin"],
  weight: ["500", "600", "700"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: { default: "MAU VOTE", template: "%s · MAU VOTE" },
  description: "Departmental elections at Modibbo Adama University Yola.",
  robots: { index: false, follow: false },
};

// Rendered per request: each page needs the fresh CSP nonce from src/proxy.ts.
export const dynamic = "force-dynamic";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#000000",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // suppressHydrationWarning: browser extensions commonly inject attributes on <html>.
    <html
      lang="en"
      className={`${jakarta.variable} ${unbounded.variable} ${geistMono.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <body className="min-h-full font-sans">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
