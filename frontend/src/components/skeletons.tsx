/**
 * Loading skeletons: grey shapes in the layout of the page that is coming,
 * shown the instant a link is tapped (route loading.tsx files) or while a
 * page fetches its data. Plain markup, usable from server components.
 */

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden className={`animate-pulse rounded-xl bg-neutral-200/80 ${className}`} />;
}

function CardSkeleton({ lines = 3 }: { lines?: number }) {
  const widths = ["w-11/12", "w-4/5", "w-2/3", "w-3/4", "w-1/2"];
  return (
    <div className="rounded-2xl bg-white p-4 shadow-card sm:p-5">
      <Skeleton className="h-5 w-1/3" />
      <div className="mt-4 space-y-3">
        {Array.from({ length: lines }, (_, i) => (
          <Skeleton key={i} className={`h-4 ${widths[i % widths.length]}`} />
        ))}
      </div>
    </div>
  );
}

function Status({ label }: { label: string }) {
  return <span className="sr-only">{label}</span>;
}

/** A titled page with a few cards: the default for signed-in pages. */
export function PageSkeleton({ label = "Loading page…" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-5">
      <Status label={label} />
      <div>
        <Skeleton className="h-8 w-56 max-w-full" />
        <Skeleton className="mt-2 h-4 w-80 max-w-full" />
      </div>
      <CardSkeleton lines={4} />
      <CardSkeleton lines={3} />
    </div>
  );
}

/** Greeting, dark summary card and quick-action tiles (the two dashboards). */
export function DashboardSkeleton() {
  return (
    <div role="status" aria-live="polite" className="space-y-5">
      <Status label="Loading dashboard…" />
      <div className="flex items-center justify-between">
        <div className="space-y-2">
          <Skeleton className="h-5 w-32" />
          <Skeleton className="h-8 w-48" />
        </div>
        <Skeleton className="size-14 rounded-2xl" />
      </div>
      <div className="animate-pulse rounded-3xl bg-neutral-300/70 p-5">
        <div className="h-5 w-1/2 rounded-lg bg-neutral-200/60" />
        <div className="mt-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-16 rounded-2xl bg-neutral-200/50" />
          ))}
        </div>
      </div>
      <div className="grid grid-cols-4 gap-2 sm:gap-3">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-20 rounded-2xl" />
        ))}
      </div>
      <CardSkeleton lines={3} />
    </div>
  );
}

/** Content of one election tab (the header and tabs stay in place). */
export function TabSkeleton() {
  return (
    <div role="status" aria-live="polite" className="space-y-5">
      <Status label="Loading…" />
      <CardSkeleton lines={4} />
      <CardSkeleton lines={2} />
    </div>
  );
}

/** Public election page: logo row, blue header card, candidate cards. */
export function PublicElectionSkeleton() {
  return (
    <div role="status" aria-live="polite">
      <Status label="Loading election…" />
      <div className="flex items-center justify-between">
        <Skeleton className="h-8 w-36" />
        <Skeleton className="h-4 w-24" />
      </div>
      <div className="mt-5 animate-pulse rounded-3xl bg-brand-200 p-5 sm:p-7">
        <div className="h-4 w-2/3 rounded-lg bg-white/50" />
        <div className="mt-3 h-7 w-4/5 rounded-lg bg-white/60" />
        <div className="mt-5 h-5 w-1/2 rounded-full bg-white/40" />
      </div>
      <div className="mt-8 space-y-3">
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex items-center gap-3 rounded-2xl bg-white p-4 shadow-card">
            <Skeleton className="size-14 rounded-full" />
            <div className="flex-1 space-y-2">
              <Skeleton className="h-4 w-1/2" />
              <Skeleton className="h-3 w-1/4" />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

/** Simple lines, for small areas inside a card. */
export function LinesSkeleton({ lines = 3, label = "Loading…" }: { lines?: number; label?: string }) {
  const widths = ["w-11/12", "w-4/5", "w-2/3", "w-3/4"];
  return (
    <div role="status" aria-live="polite" className="space-y-3 py-3">
      <Status label={label} />
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={`h-4 ${widths[i % widths.length]}`} />
      ))}
    </div>
  );
}
