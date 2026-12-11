import type { Metadata } from "next";
import { Suspense } from "react";

import { Wordmark } from "@/components/ui";

import { SetPasswordForm } from "./set-password-form";

export const metadata: Metadata = {
  title: "Set password",
  // The token in this URL is a secret: never leak it to other sites.
  referrer: "no-referrer",
};

export default function ResetPasswordPage() {
  return (
    <main className="flex min-h-screen items-start justify-center px-4 pt-16 pb-16 sm:items-center sm:pt-0">
      <div className="w-full max-w-sm animate-rise">
        <Wordmark />
        <h1 className="mt-8 font-display text-[2.25rem] leading-[1.05] font-semibold tracking-[-0.035em] text-neutral-950">Set your password</h1>
        <p className="mt-1.5 text-[0.9375rem] text-neutral-600 sm:text-sm">
          This link works once. Choose a password only your committee knows, and change it when
          committee members hand over.
        </p>
        <div className="mt-6 rounded-[28px] bg-surface p-5 shadow-card sm:p-6">
          <Suspense>
            <SetPasswordForm />
          </Suspense>
        </div>
      </div>
    </main>
  );
}
