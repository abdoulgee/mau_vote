/**
 * Loading skeletons: grey shapes in the layout of the page that is coming,
 * shown the instant a link is tapped (route loading.tsx files) or while a
 * page fetches its data. Plain markup, usable from server components.
 */

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden className={`animate-pulse rounded-lg bg-neutral-950/[0.06] ${className}`} />;
}

function CardSkeleton({ lines = 3 }: { lines?: number }) {
  const widths = ["w-11/12", "w-4/5", "w-2/3", "w-3/4", "w-1/2"];
  return (
    <div className="rounded-3xl bg-surface p-4 shadow-card sm:p-5">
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

/** Title, the main card with its figures, then a card (the two dashboards). */
export function DashboardSkeleton() {
  return (
    <div role="status" aria-live="polite" className="space-y-6">
      <Status label="Loading dashboard…" />
      <div className="space-y-2">
        <Skeleton className="h-4 w-32" />
        <Skeleton className="h-8 w-56 max-w-full" />
      </div>
      <div className="rounded-3xl bg-surface p-4 shadow-card sm:p-5">
        <Skeleton className="h-4 w-24" />
        <Skeleton className="mt-3 h-6 w-2/3" />
        <Skeleton className="mt-6 h-2 w-full rounded-full" />
        <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-12" />
          ))}
        </div>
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

/** Public election page: logo row, title block, candidate list. */
export function PublicElectionSkeleton() {
  return (
    <div role="status" aria-live="polite">
      <Status label="Loading election…" />
      <div className="flex h-10 items-center justify-between">
        <Skeleton className="h-7 w-32" />
        <Skeleton className="h-4 w-24" />
      </div>
      <div className="mt-10 space-y-3">
        <Skeleton className="h-4 w-2/3" />
        <Skeleton className="h-9 w-4/5" />
        <Skeleton className="h-4 w-1/2" />
      </div>
      <div className="mt-8 divide-y divide-neutral-950/[0.06] rounded-3xl bg-surface shadow-card">
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex items-center gap-3 p-4">
            <Skeleton className="size-11 rounded-full" />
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
