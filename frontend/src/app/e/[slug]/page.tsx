import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { PublicElection } from "./public-election";

export const metadata: Metadata = { title: "Election" };

export default function PublicElectionPage() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-4 pb-16 sm:px-6 sm:py-6">
      <Suspense fallback={<Loading />}>
        <PublicElection />
      </Suspense>
    </main>
  );
}
