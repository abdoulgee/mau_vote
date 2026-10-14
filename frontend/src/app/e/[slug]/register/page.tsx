import type { Metadata } from "next";
import { Suspense } from "react";

import { Loading } from "@/components/ui";

import { Registration } from "./registration";

export const metadata: Metadata = { title: "Register to vote" };

export default function RegisterPage() {
  return (
    <main className="mx-auto max-w-xl px-4 py-10">
      <Suspense fallback={<Loading />}>
        <Registration />
      </Suspense>
    </main>
  );
}
