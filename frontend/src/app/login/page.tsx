import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Icon } from "@/components/icons";
import { Wordmark } from "@/components/ui";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="mx-auto flex h-20 w-full max-w-6xl items-center px-5 sm:px-8">
        <Link href="/" aria-label="MAU VOTE home" className="rounded-md">
          <Wordmark />
        </Link>
      </header>
      <main className="flex flex-1 items-start justify-center px-4 pt-8 pb-16 sm:items-center sm:pt-0">
        <div className="w-full max-w-sm animate-rise">
          <span className="inline-flex rounded-full bg-brand-500 px-3 py-1.5 text-xs font-semibold text-white">ELCOM & administrators</span>
          <h1 className="mt-5 font-display text-[2.25rem] leading-[1.05] font-semibold tracking-[-0.035em] text-neutral-950">Staff sign in</h1>
          <p className="mt-2 text-[0.9375rem] text-neutral-600">For the System Administrator and department ELCOM accounts</p>
          <div className="mt-8 rounded-[28px] bg-surface p-5 shadow-card sm:p-6">
            <Suspense>
              <LoginForm />
            </Suspense>
          </div>
          <p className="mt-5 flex gap-2 text-[0.8125rem] text-neutral-600">
            <Icon name="info" className="mt-px size-4 shrink-0 text-neutral-500" />
            Students do not sign in. Open your department&apos;s election link to register or vote.
          </p>
        </div>
      </main>
    </div>
  );
}
