import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { RegisterList } from "./register-list";

export const metadata: Metadata = { title: "Voter register" };

export default function RegisterListPage() {
  return (
    <main className="mx-auto max-w-xl px-4 pt-6 pb-16 sm:px-6 sm:pt-10">
      <Suspense fallback={<Loading />}>
        <RegisterList />
      </Suspense>
    </main>
  );
}
