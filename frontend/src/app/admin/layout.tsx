import { Suspense } from "react";

import { AppShell, ShellLoading, type NavItem } from "@/components/app-shell";

const NAV: NavItem[] = [
  { href: "/admin", label: "Dashboard", short: "Home", icon: "home", exact: true },
  { href: "/admin/departments", label: "Departments", short: "Depts", icon: "building" },
  { href: "/admin/elections", label: "Elections", icon: "ballot" },
  { href: "/admin/candidates", label: "Candidates", icon: "people" },
  { href: "/admin/reports", label: "Reports", icon: "chart" },
  { href: "/admin/audit", label: "Audit log", icon: "list" },
  { href: "/admin/university", label: "University", short: "MAU", icon: "university" },
  { href: "/admin/settings", label: "Settings", icon: "settings" },
  { href: "/admin/profile", label: "Profile & security", short: "Profile", icon: "user" },
];

// The signed-in areas render on the client (they depend on the session), so
// the shell streams in behind this Suspense boundary.

export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <Suspense fallback={<ShellLoading />}>
      <AppShell role="SYSTEM_ADMIN" nav={NAV}>
        {children}
      </AppShell>
    </Suspense>
  );
}
