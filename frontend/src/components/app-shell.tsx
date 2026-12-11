"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { ApiError, type Role } from "@/lib/api";
import { homeFor, useLogout, useMe } from "@/lib/auth";

import { Icon, type IconName } from "./icons";
import { PendingLabel } from "./pending";
import { Alert, Button, Wordmark } from "./ui";
import { PageSkeleton, Skeleton } from "./skeletons";

/** `short` is the label under the icon in the phone tab bar. */
export type NavItem = { href: string; label: string; icon: IconName; short?: string; exact?: boolean };

// The phone tab bar holds at most five entries; beyond that, the last is "More".
const TAB_BAR_SLOTS = 5;

const CONTENT = "mx-auto w-full max-w-6xl px-4 sm:px-6 lg:px-10";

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
  const area =
    user.role === "SYSTEM_ADMIN"
      ? { name: "System administration", detail: "All departments" }
      : { name: `${user.department?.management_name} ELCOM`, detail: user.department?.name ?? "" };

  const isActive = (item: NavItem) =>
    item.exact ? pathname === item.href : pathname === item.href || pathname.startsWith(`${item.href}/`);

  const tabs = nav.length <= TAB_BAR_SLOTS ? nav : nav.slice(0, TAB_BAR_SLOTS - 1);
  const overflow = nav.length <= TAB_BAR_SLOTS ? [] : nav.slice(TAB_BAR_SLOTS - 1);
  const overflowActive = overflow.some(isActive);

  return (
    <div className="min-h-screen">
      {/* Desktop sidebar */}
      <aside className="theme-dark fixed inset-y-0 left-0 z-30 hidden w-64 flex-col md:flex print:hidden">
        <div className="flex h-20 shrink-0 items-center px-6">
          <Link href={homeFor(user.role)} aria-label="MAU VOTE home" className="rounded-md">
            <Wordmark />
          </Link>
        </div>
        <div className="mx-4 mb-6 rounded-3xl bg-brand-500 px-4 py-3.5 text-white">
          <p className="truncate font-display text-sm font-semibold">{area.name}</p>
          <p className="mt-0.5 truncate text-xs text-white/70">{area.detail}</p>
        </div>
        <nav aria-label="Main" className="flex flex-1 flex-col gap-1 overflow-y-auto px-4">
          {nav.map((item) => {
            const active = isActive(item);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`flex h-11 shrink-0 items-center gap-3 rounded-full px-4 text-sm font-semibold transition-colors ${
                  active ? "bg-white text-ink" : "text-neutral-600 hover:bg-white/[0.06] hover:text-neutral-950"
                }`}
              >
                <Icon name={item.icon} className="size-[18px] shrink-0" />
                <PendingLabel>{item.label}</PendingLabel>
              </Link>
            );
          })}
        </nav>
        <div className="m-4 flex items-center justify-between gap-2 rounded-full bg-surface py-1.5 pr-1.5 pl-4">
          <p className="min-w-0 truncate text-sm text-neutral-600">
            <span className="font-mono text-neutral-950">{user.username}</span>
          </p>
          <Button variant="light" className="min-h-9 shrink-0 px-3.5 text-xs sm:min-h-9 sm:text-xs" onClick={() => logout.mutate()} loading={logout.isPending}>
            Sign out
          </Button>
        </div>
      </aside>

      {/* Phone top bar */}
      <header className="sticky top-0 z-30 bg-neutral-100/85 backdrop-blur-md md:hidden print:hidden">
        <div className="flex h-16 items-center justify-between gap-3 px-4">
          <Link href={homeFor(user.role)} aria-label="MAU VOTE home" className="flex min-w-0 items-center gap-3">
            <Wordmark compact />
            <span className="min-w-0">
              <span className="block truncate font-display text-sm leading-tight font-semibold text-neutral-950">{area.name}</span>
              <span className="block truncate text-xs leading-tight text-neutral-600">{area.detail}</span>
            </span>
          </Link>
          <button
            type="button"
            onClick={() => logout.mutate()}
            aria-label="Sign out"
            className="grid size-11 shrink-0 place-items-center rounded-full bg-surface text-neutral-950 shadow-card transition-colors active:bg-neutral-200"
          >
            <Icon name="logout" className="size-5" />
          </button>
        </div>
      </header>

      <main className="pb-32 md:pb-16 md:pl-64 print:p-0">
        <div className={`${CONTENT} animate-rise pt-4 md:pt-12`}>
          {user.totp_required && !user.totp_enabled && !pathname.endsWith("/profile") && (
            <div className="mb-6 print:hidden">
              <Alert tone="warning" title="Turn on two-factor sign-in">
                Your account must use an authenticator app.{" "}
                <Link href={`${homeFor(user.role)}/profile`} className="font-medium underline underline-offset-2">
                  Set it up now
                </Link>
              </Alert>
            </div>
          )}
          {children}
        </div>
      </main>

      {/* Phones: docked tab bar, and a sheet for the sections that do not fit. */}
      {menuOpen && (
        <>
          <button
            aria-label="Close menu"
            tabIndex={-1}
            className="fixed inset-0 z-30 bg-neutral-950/30 md:hidden"
            onClick={() => setMenuOpen(false)}
          />
          <div
            id="more-menu"
            className="theme-dark fixed inset-x-4 bottom-[calc(6rem+env(safe-area-inset-bottom))] z-40 animate-rise rounded-[28px] bg-neutral-50 p-2 shadow-float md:hidden"
          >
            {overflow.map((item) => {
              const active = isActive(item);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-12 items-center gap-3 rounded-full px-4 text-[0.9375rem] font-semibold ${
                    active ? "bg-white text-ink" : "text-neutral-800 active:bg-white/[0.06]"
                  }`}
                >
                  <Icon name={item.icon} className="size-5" />
                  {item.label}
                </Link>
              );
            })}
          </div>
        </>
      )}
      <nav
        aria-label="Main"
        className="theme-dark fixed inset-x-4 bottom-[max(1rem,env(safe-area-inset-bottom))] z-40 flex rounded-full bg-neutral-50 p-1.5 shadow-[0_12px_32px_rgb(0_0_0/0.35)] md:hidden print:hidden"
      >
        {tabs.map((item) => (
          <TabLink key={item.href} item={item} active={isActive(item)} onClick={() => setMenuOpen(false)} />
        ))}
        {overflow.length > 0 && (
          <button
            type="button"
            onClick={() => setMenuOpen((open) => !open)}
            aria-expanded={menuOpen}
            aria-controls="more-menu"
            aria-label="More"
            className="flex min-h-14 flex-1 items-center justify-center"
          >
            <span
              className={`grid size-12 place-items-center rounded-full transition-colors ${
                menuOpen || overflowActive ? "bg-white text-ink" : "text-neutral-500"
              }`}
            >
              <Icon name="more" className="size-[22px]" />
            </span>
          </button>
        )}
      </nav>
    </div>
  );
}

function TabLink({ item, active, onClick }: { item: NavItem; active: boolean; onClick: () => void }) {
  // Icon-only tabs; the current one sits in a white circle (Honestpoll).
  return (
    <Link
      href={item.href}
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      aria-label={item.label}
      title={item.label}
      className="flex min-h-14 flex-1 items-center justify-center"
    >
      <span className={`grid size-12 place-items-center rounded-full transition-colors ${active ? "bg-white text-ink" : "text-neutral-500 active:text-neutral-950"}`}>
        <Icon name={item.icon} className="size-[22px]" />
      </span>
      <span className="sr-only">
        <PendingLabel>{item.short ?? item.label}</PendingLabel>
      </span>
    </Link>
  );
}

/** First load of a signed-in area: the shell's outline, then the page skeleton. */
export function ShellLoading() {
  return (
    <div className="min-h-screen">
      <div className="theme-dark fixed inset-y-0 left-0 hidden w-64 md:block">
        <div className="flex h-20 items-center px-6">
          <Wordmark />
        </div>
        <div className="space-y-1.5 px-4">
          <Skeleton className="mb-6 h-16 rounded-3xl" />
          {[0, 1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-11 rounded-full" />
          ))}
        </div>
      </div>
      <div className="flex h-16 items-center justify-between px-4 md:hidden">
        <Wordmark />
        <Skeleton className="size-9 rounded-full" />
      </div>
      <div className="md:pl-64">
        <div className={`${CONTENT} pt-4 md:pt-12`}>
          <PageSkeleton />
        </div>
      </div>
    </div>
  );
}
