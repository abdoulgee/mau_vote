import { PublicElectionSkeleton } from "@/components/skeletons";

// Shown the instant a link is tapped, while the next page loads.
export default function Loading() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-4 pb-16 sm:px-6 sm:py-6">
      <PublicElectionSkeleton />
    </main>
  );
}
