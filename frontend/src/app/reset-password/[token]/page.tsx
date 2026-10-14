import type { Metadata } from "next";
import { Suspense } from "react";

import { SetPasswordForm } from "./set-password-form";

export const metadata: Metadata = {
  title: "Set password",
  // The token in this URL is a secret: never leak it to other sites.
  referrer: "no-referrer",
};

export default function ResetPasswordPage() {
  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <p className="text-sm font-semibold text-emerald-800">MAU VOTE</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">Set your password</h1>
        <p className="mt-1 text-sm text-slate-600">
          This link works once. Choose a password only your committee knows, and change it when
          committee members hand over.
        </p>
        <div className="mt-8 rounded-lg bg-white p-6 shadow-sm ring-1 ring-slate-200">
          <Suspense>
            <SetPasswordForm />
          </Suspense>
        </div>
      </div>
    </main>
  );
}
