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

  const tabs = nav.length <= TAB_BAR_SLOTS ? nav : nav.slice(0, TAB_BAR_SLOTS - 1);
  const overflow = nav.length <= TAB_BAR_SLOTS ? [] : nav.slice(TAB_BAR_SLOTS - 1);
  const overflowActive = overflow.some(isActive);

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 bg-neutral-100/90 backdrop-blur print:hidden">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex min-w-0 items-center gap-3">
            <Link href={homeFor(user.role)} aria-label="MAU VOTE home">
              <Wordmark />
            </Link>
            <span className="hidden truncate border-l border-neutral-300 pl-3 text-sm text-neutral-600 lg:inline">{areaLabel}</span>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden text-sm text-neutral-600 sm:inline">
              Signed in as <strong className="font-medium text-neutral-900">{user.username}</strong>
            </span>
            <span className="hidden sm:block">
              <Button variant="secondary" onClick={() => logout.mutate()} loading={logout.isPending}>
                Sign out
              </Button>
            </span>
            <button
              type="button"
              onClick={() => logout.mutate()}
              aria-label="Sign out"
              className="grid size-11 place-items-center rounded-full bg-white text-neutral-800 shadow-card sm:hidden"
            >
              <Icon name="logout" />
            </button>
          </div>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-7xl flex-1 gap-8 px-4 pt-2 pb-28 md:pt-4 md:pb-10">
        {/* Desktop sidebar */}
        <nav aria-label="Main" className="sticky top-20 hidden h-fit w-56 shrink-0 flex-col gap-1 md:flex print:hidden">
          {nav.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={isActive(item) ? "page" : undefined}
              className={`flex min-h-10 items-center gap-3 rounded-xl px-3 text-sm transition-colors ${
                isActive(item)
                  ? "bg-neutral-900 font-medium text-white"
                  : "text-neutral-700 hover:bg-white hover:text-neutral-950"
              }`}
            >
              <Icon name={item.icon} className="size-[1.15rem]" />
              <PendingLabel>{item.label}</PendingLabel>
            </Link>
          ))}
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

      {/* Phones: floating tab bar, and a sheet for the sections that do not fit. */}
      {menuOpen && (
        <>
          <button
            aria-label="Close menu"
            tabIndex={-1}
            className="fixed inset-0 z-30 bg-neutral-950/40 md:hidden"
            onClick={() => setMenuOpen(false)}
          />
          <div id="more-menu" className="fixed inset-x-3 bottom-[5.75rem] z-40 rounded-3xl bg-white p-2 shadow-xl md:hidden">
            <p className="px-3 pt-2 pb-1 text-xs text-neutral-600">{areaLabel}</p>
            {overflow.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMenuOpen(false)}
                aria-current={isActive(item) ? "page" : undefined}
                className={`flex min-h-12 items-center gap-3 rounded-2xl px-3 text-sm ${
                  isActive(item) ? "bg-brand-50 font-semibold text-brand-700" : "text-neutral-800 active:bg-neutral-100"
                }`}
              >
                <Icon name={item.icon} />
                {item.label}
              </Link>
            ))}
          </div>
        </>
      )}
      <nav
        aria-label="Main"
        className="fixed inset-x-3 bottom-[max(0.75rem,env(safe-area-inset-bottom))] z-40 flex justify-between gap-1 rounded-3xl bg-neutral-900 p-1.5 shadow-xl md:hidden print:hidden"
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
            className={`flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl text-[0.68rem] font-medium ${
              menuOpen || overflowActive ? "bg-white text-neutral-900" : "text-neutral-400"
            }`}
          >
            <Icon name="more" />
            More
          </button>
        )}
      </nav>
    </div>
  );
}

function TabLink({ item, active, onClick }: { item: NavItem; active: boolean; onClick: () => void }) {
  return (
    <Link
      href={item.href}
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={`flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 rounded-2xl text-[0.68rem] font-medium transition-colors ${
        active ? "bg-white text-neutral-900" : "text-neutral-400 active:text-white"
      }`}
    >
      <Icon name={item.icon} />
      <PendingLabel>{item.short ?? item.label}</PendingLabel>
    </Link>
  );
}

/** First load of a signed-in area: the shell's outline, then the page skeleton. */
export function ShellLoading() {
  return (
    <div className="min-h-screen">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3">
        <Wordmark />
        <Skeleton className="size-11 rounded-full" />
      </div>
      <div className="mx-auto flex max-w-7xl gap-8 px-4 pt-2">
        <div className="hidden w-56 shrink-0 space-y-2 md:block">
          {[0, 1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-10" />
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <PageSkeleton />
        </div>
      </div>
    </div>
  );
}
