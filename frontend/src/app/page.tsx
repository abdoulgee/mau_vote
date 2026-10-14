import Link from "next/link";

import { PublicElections } from "@/components/public-elections";

export default function Home() {
  return (
    <main className="mx-auto max-w-3xl px-6 py-16">
      <p className="text-sm font-semibold uppercase tracking-wider text-emerald-700">
        Modibbo Adama University
      </p>
      <h1 className="mt-2 text-4xl font-semibold tracking-tight text-slate-900">MAU VOTE</h1>
      <p className="mt-4 max-w-xl text-lg text-slate-600">
        Departmental elections, run online by each department&apos;s electoral committee.
      </p>
      <p className="mt-4 max-w-xl text-sm text-slate-500">
        Students: open your department&apos;s election below, or use the link shared by your ELCOM.
        You do not need an account.
      </p>

      <section className="mt-10">
        <h2 className="mb-3 text-lg font-semibold text-slate-900">Elections</h2>
        <PublicElections />
      </section>

      <div className="mt-12 border-t border-slate-200 pt-6">
        <Link href="/login" className="text-sm font-medium text-emerald-700 hover:underline">
          Staff &amp; ELCOM sign in
        </Link>
      </div>
    </main>
  );
}
