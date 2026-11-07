import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { SecureArt } from "@/components/illustrations";
import { Wordmark } from "@/components/ui";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <Link href="/" aria-label="MAU VOTE home">
          <Wordmark />
        </Link>
        <SecureArt className="mt-6 w-40" />
        <h1 className="mt-4 text-2xl font-semibold tracking-tight text-neutral-900">Sign in</h1>
        <p className="mt-1 text-sm text-neutral-600">
          For the System Administrator and department ELCOM accounts. Students do not sign in.
        </p>
        <div className="mt-8 rounded-2xl bg-white p-6 shadow-card">
          <Suspense>
            <LoginForm />
          </Suspense>
        </div>
      </div>
    </main>
  );
}
