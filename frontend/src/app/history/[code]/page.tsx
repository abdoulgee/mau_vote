import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { DepartmentHistory } from "./department-history";

export const metadata: Metadata = { title: "Election history" };

export default function HistoryPage() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <Suspense fallback={<Loading />}>
        <DepartmentHistory />
      </Suspense>
    </main>
  );
}
