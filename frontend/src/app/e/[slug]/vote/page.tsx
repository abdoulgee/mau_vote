import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { VotingBooth } from "./voting-booth";

export const metadata: Metadata = { title: "Vote" };

export default function VotePage() {
  return (
    <main className="mx-auto max-w-xl px-4 py-8">
      <Suspense fallback={<Loading />}>
        <VotingBooth />
      </Suspense>
    </main>
  );
}
