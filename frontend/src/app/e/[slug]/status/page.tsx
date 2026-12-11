import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { StatusCheck } from "./status-check";

export const metadata: Metadata = { title: "Registration status" };

export default function StatusPage() {
  return (
    <main className="mx-auto max-w-md px-4 pt-6 pb-16 sm:px-6 sm:pt-10">
      <Suspense fallback={<Loading />}>
        <StatusCheck />
      </Suspense>
    </main>
  );
}
