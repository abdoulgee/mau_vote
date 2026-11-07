import { PublicElectionSkeleton } from "@/components/skeletons";

// Shown the instant a link is tapped, while the next page loads.
export default function Loading() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <PublicElectionSkeleton />
    </main>
  );
}
