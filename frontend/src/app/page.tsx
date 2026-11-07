import Link from "next/link";

import { PublicElections } from "@/components/public-elections";
import { Wordmark } from "@/components/ui";

const STEPS = [
  { title: "Register", text: "Use your department's link and your matric number." },
  { title: "Save your code", text: "You get a voting code once. Keep it safe." },
  { title: "Vote", text: "On voting day, enter your matric number and code." },
];

export default function Home() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-5 sm:px-6 sm:py-10">
      <header className="flex items-center justify-between gap-3">
        <Wordmark />
        <Link href="/login" className="text-sm font-medium text-neutral-700 hover:text-neutral-950 hover:underline">
          Staff sign in
        </Link>
      </header>

      <section className="mt-5 rounded-3xl bg-neutral-900 px-5 py-7 text-white sm:mt-8 sm:px-10 sm:py-10">
        <p className="text-xs font-semibold tracking-wider text-brand-300 uppercase">Modibbo Adama University</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">Departmental elections, online</h1>
        <p className="mt-3 max-w-xl text-neutral-300">
          Each department&apos;s electoral committee runs its own election. Students need no account, and every vote is secret.
        </p>
        <ol className="mt-6 grid gap-3 sm:grid-cols-3">
          {STEPS.map((step, i) => (
            <li key={step.title} className="flex gap-3 rounded-2xl bg-white/[0.06] p-3.5 sm:block">
              <span className="grid size-7 shrink-0 place-items-center rounded-full bg-brand-500 text-sm font-bold text-white">
                {i + 1}
              </span>
              <span className="block sm:mt-2">
                <span className="block text-sm font-semibold">{step.title}</span>
                <span className="block text-sm text-neutral-300">{step.text}</span>
              </span>
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-8">
        <h2 className="mb-3 text-lg font-semibold text-neutral-950">Elections</h2>
        <PublicElections />
      </section>
    </main>
  );
}
