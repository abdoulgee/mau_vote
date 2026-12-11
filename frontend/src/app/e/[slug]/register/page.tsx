import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { Registration } from "./registration";

export const metadata: Metadata = { title: "Register to vote" };

export default function RegisterPage() {
  return (
    <main className="mx-auto max-w-xl px-4 pt-6 pb-16 sm:px-6 sm:pt-10">
      <Suspense fallback={<Loading />}>
        <Registration />
      </Suspense>
    </main>
  );
}
