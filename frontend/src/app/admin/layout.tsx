import { Suspense } from "react";

import { AppShell, ShellLoading } from "@/components/app-shell";

const NAV = [
  { href: "/admin", label: "Dashboard", exact: true },
  { href: "/admin/departments", label: "Departments" },
  { href: "/admin/elections", label: "Elections" },
  { href: "/admin/candidates", label: "Candidates" },
  { href: "/admin/reports", label: "Reports" },
  { href: "/admin/audit", label: "Audit log" },
  { href: "/admin/settings", label: "Settings" },
  { href: "/admin/profile", label: "Profile & security" },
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
