import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { StatusCheck } from "./status-check";

export const metadata: Metadata = { title: "Registration status" };

export default function StatusPage() {
  return (
    <main className="mx-auto max-w-md px-4 py-10">
      <Suspense fallback={<Loading />}>
        <StatusCheck />
      </Suspense>
    </main>
  );
}
