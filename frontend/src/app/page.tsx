import Link from "next/link";

import { buttonClass } from "@/components/button-class";
import { Icon } from "@/components/icons";
import { HeroCards } from "@/components/illustrations";
import { PublicElections } from "@/components/public-elections";
import { UniversityContact, UniversitySections } from "@/components/university";
import { Wordmark } from "@/components/ui";

// Each step is a card in the reference palette (Honestpoll): mint, sand, citron.
const STEPS = [
  { title: "Register", text: "Open your department's link and enter your matric number.", tone: "bg-mint" },
  { title: "Keep your code", text: "You receive a voting code once. Screenshot it or write it down.", tone: "bg-sand" },
  { title: "Vote", text: "On voting day, enter your matric number and code, then choose.", tone: "bg-citron" },
] as const;

export default function Home() {
  return (
    <div className="theme-dark min-h-screen overflow-x-hidden">
      <header className="mx-auto flex h-20 max-w-6xl items-center justify-between gap-3 px-5 sm:px-8">
        <Link href="/" aria-label="MAU VOTE home" className="rounded-full">
          <Wordmark />
        </Link>
        <div className="flex items-center gap-1">
          <span className="hidden sm:contents">
            <a href="#university" className={buttonClass("ghost", "min-h-10 px-4 sm:min-h-10")}>
              The university
            </a>
          </span>
          <Link href="/login" className={buttonClass("secondary", "min-h-10 px-4 sm:min-h-10")}>
            Staff sign in
          </Link>
        </div>
      </header>

      <main>
        <section className="mx-auto grid max-w-6xl items-center gap-16 px-5 pt-6 pb-20 sm:px-8 md:grid-cols-[1.15fr_1fr] md:pt-16 md:pb-28">
          <div className="animate-rise">
            <span className="inline-flex items-center gap-2 rounded-full bg-neutral-950/[0.08] px-3 py-1.5 text-xs font-semibold text-neutral-800">
              <span className="size-1.5 rounded-full bg-volt" />
              Modibbo Adama University Yola
            </span>
            <h1 className="mt-6 font-display text-[2.5rem] leading-[1.02] font-semibold tracking-[-0.04em] text-neutral-950 sm:text-[3.5rem] lg:text-[4.25rem]">
              Vote in your department&apos;s election from your phone
            </h1>
            <p className="mt-6 max-w-md text-lg leading-relaxed text-neutral-600">
              No account needed. Your choices are secret: nobody, not even the ELCOM, can see how you voted.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <a href="#elections" className={buttonClass("light", "min-h-14 px-7 text-base sm:min-h-14 sm:text-base")}>
                Find my election
                <Icon name="arrow" className="size-[18px]" />
              </a>
              <a href="#how" className={buttonClass("ghost", "min-h-14 px-6 text-base sm:min-h-14 sm:text-base")}>
                How it works
              </a>
            </div>
          </div>
          <HeroCards className="mx-auto w-full max-w-[24rem] animate-rise [animation-delay:100ms]" />
        </section>

        <section id="elections" className="scroll-mt-4">
          <div className="mx-auto max-w-6xl px-5 py-14 sm:px-8">
            <div className="flex items-end justify-between gap-4">
              <div>
                <h2 className="font-display text-[1.75rem] leading-tight font-semibold tracking-[-0.03em] text-neutral-950 sm:text-[2.25rem]">Elections</h2>
                <p className="mt-2 text-neutral-600">Open, upcoming and recently published, across departments</p>
              </div>
            </div>
            <div className="mt-8">
              <PublicElections />
            </div>
          </div>
        </section>

        <section id="how" className="scroll-mt-4">
          <div className="mx-auto max-w-6xl px-5 py-14 sm:px-8">
            <h2 className="font-display text-[1.75rem] leading-tight font-semibold tracking-[-0.03em] text-neutral-950 sm:text-[2.25rem]">How it works</h2>
            <ol className="mt-8 grid gap-4 sm:grid-cols-3">
              {STEPS.map((step, i) => (
                <li key={step.title} className={`flex min-h-56 flex-col rounded-[28px] p-6 text-ink ${step.tone}`}>
                  <span className="grid size-11 place-items-center rounded-full bg-ink font-display text-sm font-semibold text-white">{i + 1}</span>
                  <p className="mt-auto pt-10 font-display text-[1.375rem] leading-tight font-semibold tracking-[-0.02em]">{step.title}</p>
                  <p className="mt-2 text-[0.9375rem] font-medium text-ink/70">{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <UniversitySections />
      </main>

      <footer className="mx-auto max-w-6xl px-5 pt-6 pb-10 sm:px-8">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-[28px] bg-surface px-6 py-5 text-sm text-neutral-600">
          <span>
            MAU VOTE · Departmental elections, Modibbo Adama University, Yola
            <UniversityContact />
          </span>
          <span className="inline-flex items-center gap-2">
            <Icon name="lock" className="size-4" />
            Secret ballot · One vote per student
          </span>
        </div>
      </footer>
    </div>
  );
}
