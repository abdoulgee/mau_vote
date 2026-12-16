import { Suspense } from "react";

import { AppShell, ShellLoading, type NavItem } from "@/components/app-shell";

const NAV: NavItem[] = [
  { href: "/elcom", label: "Overview", short: "Home", icon: "home", exact: true },
  { href: "/elcom/elections", label: "Elections", icon: "ballot" },
  { href: "/elcom/history", label: "History", icon: "clock" },
  { href: "/elcom/settings", label: "Department settings", short: "Settings", icon: "settings" },
  { href: "/elcom/profile", label: "Profile & security", short: "Profile", icon: "user" },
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
