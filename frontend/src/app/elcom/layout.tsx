import { Suspense } from "react";

import { AppShell, ShellLoading } from "@/components/app-shell";

const NAV = [
  { href: "/elcom", label: "Overview", exact: true },
  { href: "/elcom/elections", label: "Elections" },
  { href: "/elcom/history", label: "History" },
  { href: "/elcom/profile", label: "Profile & security" },
];

// The signed-in areas render on the client (they depend on the session), so
// the shell streams in behind this Suspense boundary.

export default function ElcomLayout({ children }: LayoutProps<"/elcom">) {
  return (
    <Suspense fallback={<ShellLoading />}>
      <AppShell role="DEPARTMENT_ELCOM" nav={NAV}>
        {children}
      </AppShell>
    </Suspense>
  );
}
