import Link from "next/link";

import { buttonClass } from "@/components/button-class";
import { Icon } from "@/components/icons";
import { HeroArt } from "@/components/illustrations";
import { PublicElections } from "@/components/public-elections";
import { Wordmark } from "@/components/ui";

const STEPS = [
  { title: "Register", text: "Open your department's link and enter your matric number.", icon: "user" },
  { title: "Keep your code", text: "You receive a voting code once. Screenshot it or write it down.", icon: "ballot" },
  { title: "Vote", text: "On voting day, enter your matric number and code, then choose.", icon: "home" },
] as const;

export default function Home() {
  return (
    <main className="mx-auto max-w-4xl px-4 py-5 sm:px-6 sm:py-8">
      <header className="flex items-center justify-between gap-3">
        <Wordmark />
        <Link href="/login" className={buttonClass("secondary", "min-h-10 rounded-full px-4")}>
          Staff sign in
        </Link>
      </header>

      <section className="mt-5 overflow-hidden rounded-3xl bg-neutral-900 text-white sm:mt-8">
        <div className="grid items-center gap-2 sm:grid-cols-[1.1fr_1fr]">
          <div className="order-2 px-5 pb-7 sm:order-1 sm:py-10 sm:pl-10">
            <p className="text-xs font-semibold tracking-wider text-brand-300 uppercase">Modibbo Adama University</p>
            <h1 className="mt-2 text-3xl leading-tight font-semibold tracking-tight sm:text-4xl">
              Vote in your department&apos;s election from your phone
            </h1>
            <p className="mt-3 text-neutral-300">No account needed. Your choices are secret: nobody can see how you voted.</p>
            <a href="#elections" className={buttonClass("primary", "mt-6 min-h-12 w-full text-base font-semibold sm:w-auto sm:px-6")}>
              Find my election
            </a>
          </div>
          <HeroArt className="order-1 mx-auto w-full max-w-sm px-4 pt-6 sm:order-2 sm:pt-0" />
        </div>
      </section>

      <section id="elections" className="mt-10 scroll-mt-6">
        <h2 className="mb-3 text-lg font-semibold text-neutral-950">Elections</h2>
        <PublicElections />
      </section>

      <section className="mt-10">
        <h2 className="mb-3 text-lg font-semibold text-neutral-950">How it works</h2>
        <ol className="grid gap-3 sm:grid-cols-3">
          {STEPS.map((step, i) => (
            <li key={step.title} className="flex gap-3 rounded-2xl bg-white p-4 shadow-card sm:block">
              <span className="relative grid size-11 shrink-0 place-items-center rounded-2xl bg-brand-50 text-brand-500">
                <Icon name={step.icon} />
                <span className="absolute -top-1.5 -right-1.5 grid size-5 place-items-center rounded-full bg-brand-500 text-[0.65rem] font-bold text-white">
                  {i + 1}
                </span>
              </span>
              <span className="block sm:mt-3">
                <span className="block font-semibold text-neutral-950">{step.title}</span>
                <span className="mt-0.5 block text-sm text-neutral-600">{step.text}</span>
              </span>
            </li>
          ))}
        </ol>
      </section>

      <footer className="mt-12 flex flex-wrap items-center justify-between gap-2 border-t border-neutral-200 pt-5 text-xs text-neutral-600">
        <span>MAU VOTE · Departmental elections, Modibbo Adama University</span>
        <span className="inline-flex items-center gap-1.5">
          <Icon name="ballot" className="size-4" /> Secret ballot · One vote per student
        </span>
      </footer>
    </main>
  );
}
