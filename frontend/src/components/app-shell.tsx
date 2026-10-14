"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { ApiError, type Role } from "@/lib/api";
import { homeFor, useLogout, useMe } from "@/lib/auth";

import { Alert, Button, Loading } from "./ui";

export type NavItem = { href: string; label: string; exact?: boolean };

/**
 * Shell for the signed-in areas. The role check here only decides what to
 * render; the API independently refuses every request the role may not make.
 */
export function AppShell({
  role,
  nav,
  children,
}: {
  role: Role;
  nav: NavItem[];
  children: ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const me = useMe();
  const logout = useLogout();
  const [menuOpen, setMenuOpen] = useState(false);

  const unauthenticated = me.error instanceof ApiError && me.error.status === 401;
  const wrongRole = me.data && me.data.role !== role;

  useEffect(() => {
    if (unauthenticated) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    else if (wrongRole && me.data) router.replace(homeFor(me.data.role));
  }, [unauthenticated, wrongRole, me.data, pathname, router]);

  if (me.isPending || unauthenticated || wrongRole) {
    // Children stay mounted (hidden) so Next.js can still render and validate
    // the page segment. They show nothing sensitive: every page fetches its
    // own data, which the API authorizes.
    return (
      <>
        <ShellLoading />
        <div hidden>{children}</div>
      </>
    );
  }
  if (me.isError) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16">
        <Alert tone="error" title="Could not load your account">
          Check your connection and reload the page.
        </Alert>
      </div>
    );
  }

  const user = me.data;
  const areaLabel =
    user.role === "SYSTEM_ADMIN"
      ? "System Administration"
      : `${user.department?.management_name} — ELCOM Portal`;

  const isActive = (item: NavItem) =>
    item.exact ? pathname === item.href : pathname === item.href || pathname.startsWith(`${item.href}/`);

  const navLinks = nav.map((item) => (
    <Link
      key={item.href}
      href={item.href}
      onClick={() => setMenuOpen(false)}
      aria-current={isActive(item) ? "page" : undefined}
      className={
        isActive(item)
          ? "rounded-md bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-800"
          : "rounded-md px-3 py-2 text-sm text-slate-700 hover:bg-slate-100"
      }
    >
      {item.label}
    </Link>
  ));

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-slate-200 bg-white print:hidden">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3">
          <div className="flex items-center gap-3">
            <button
              className="rounded-md p-2 text-slate-600 hover:bg-slate-100 md:hidden"
              onClick={() => setMenuOpen((open) => !open)}
              aria-label="Toggle navigation"
              aria-expanded={menuOpen}
            >
              <svg className="size-5" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
                <path d="M3 5h14v1.5H3zM3 9.25h14v1.5H3zM3 13.5h14V15H3z" />
              </svg>
            </button>
            <Link href={homeFor(user.role)} className="font-semibold text-emerald-800">
              MAU VOTE
            </Link>
            <span className="hidden text-sm text-slate-500 sm:inline">{areaLabel}</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-slate-600 sm:inline">
              Signed in as <strong className="font-medium text-slate-900">{user.username}</strong>
            </span>
            <Button variant="secondary" onClick={() => logout.mutate()} loading={logout.isPending}>
              Sign out
            </Button>
          </div>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-7xl flex-1 gap-6 px-4 py-6">
        <nav
          aria-label="Main"
          className={`${menuOpen ? "flex" : "hidden"} absolute inset-x-0 top-14 z-10 flex-col gap-1 border-b border-slate-200 bg-white p-3 shadow md:static md:flex md:w-52 md:shrink-0 md:border-0 md:bg-transparent md:p-0 md:shadow-none print:hidden`}
        >
          {navLinks}
        </nav>
        <main className="min-w-0 flex-1">
          {user.totp_required && !user.totp_enabled && !pathname.endsWith("/profile") && (
            <div className="mb-4 print:hidden">
              <Alert tone="warning" title="Turn on two-factor sign-in">
                Your account must use an authenticator app.{" "}
                <Link href={`${homeFor(user.role)}/profile`} className="font-medium underline">
                  Set it up now
                </Link>
                .
              </Alert>
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}

export function ShellLoading() {
  return (
    <div className="mx-auto max-w-5xl px-4">
      <Loading />
    </div>
  );
}
