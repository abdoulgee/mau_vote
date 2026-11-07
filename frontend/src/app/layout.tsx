import type { Metadata, Viewport } from "next";
import { Geist_Mono, Poppins } from "next/font/google";

import { Providers } from "./providers";
import "./globals.css";

// Geometric, rounded sans in the style of the reference design. Self-hosted
// by next/font at build time, so it satisfies the CSP (font-src 'self').
const poppins = Poppins({
  variable: "--font-poppins",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: { default: "MAU VOTE", template: "%s · MAU VOTE" },
  description: "Departmental elections at Modibbo Adama University.",
  robots: { index: false, follow: false },
};

// Rendered per request: each page needs the fresh CSP nonce from src/proxy.ts.
export const dynamic = "force-dynamic";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#f4f4f6",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // suppressHydrationWarning: browser extensions commonly inject attributes on <html>.
    <html
      lang="en"
      className={`${poppins.variable} ${geistMono.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <body className="min-h-full font-sans">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
