/**
 * MAU VOTE visuals, built in code from the product's own world: the ballot
 * slip, its tear-off stub and the ink tick. No network request and no CSP
 * exception. Every piece is decorative (aria-hidden); the text around it says
 * the same thing.
 */

import { InkTick } from "./icons";

const TERRACOTTA = "#d07348"; // MAU primary, from mau.edu.ng
const GOLD = "#f5d060";

/**
 * The logo mark: an "M" (Modibbo Adama University) whose last stroke rises
 * into a tick (the vote), with a gold dot for the ballot cast. Master files
 * and exports live in /branding at the repository root.
 */
export function LogoMark({ className = "size-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden>
      <rect width="64" height="64" rx="18" fill={TERRACOTTA} />
      <path d="M17 45V21.5L30.5 38 49 16" fill="none" stroke="#fff" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="49" cy="45" r="4.5" fill={GOLD} />
    </svg>
  );
}

/** A tear line: dashed rule with a notch at each end, as on a ballot stub. */
export function Perforation({ className = "", notch = "bg-neutral-100" }: { className?: string; notch?: string }) {
  return (
    <div aria-hidden className={`relative h-5 ${className}`}>
      <span className={`absolute top-1/2 -left-2.5 size-5 -translate-y-1/2 rounded-full ${notch}`} />
      <span className="absolute inset-x-5 top-1/2 border-t-2 border-dashed border-current opacity-25" />
      <span className={`absolute top-1/2 -right-2.5 size-5 -translate-y-1/2 rounded-full ${notch}`} />
    </div>
  );
}

const HERO_ROWS = [
  { name: "Aisha Lawal", level: "300 level", picked: false },
  { name: "Tunde Ogunleye", level: "400 level", picked: true },
  { name: "Zainab Abubakar", level: "300 level", picked: false },
];

/**
 * Home hero: a ballot card in the Honestpoll style (mint card, black pill rows,
 * the chosen row in lime) over an electric-blue turnout tile in the PingPoll
 * style. Plausible sample content, not real candidates.
 */
export function HeroCards({ className = "" }: { className?: string }) {
  return (
    <div aria-hidden className={`relative select-none ${className}`}>
      {/* Turnout tile, behind */}
      <div className="absolute -top-2 right-0 w-[62%] rotate-[6deg] rounded-[28px] bg-brand-500 p-5 text-white sm:-top-6">
        <p className="text-xs font-semibold text-white/75">Turnout</p>
        <p className="mt-1 font-display text-[2.25rem] leading-none font-semibold tracking-[-0.03em]">64%</p>
        <div className="mt-4 h-2.5 overflow-hidden rounded-full bg-white/20">
          <div className="h-full w-[64%] rounded-full bg-volt" />
        </div>
        <p className="mt-2 text-xs font-medium text-white/70">412 of 640 voters</p>
      </div>

      {/* Ballot card, in front */}
      <div className="relative mt-24 w-[88%] -rotate-[4deg] rounded-[28px] bg-mint p-4 text-ink shadow-[0_24px_60px_rgb(0_0_0/0.45)] sm:mt-28 sm:p-5">
        <div className="flex items-center justify-between">
          <span className="rounded-full bg-ink/10 px-2.5 py-1 text-[0.6875rem] font-semibold">Position 1 of 4</span>
          <span className="text-[0.6875rem] font-semibold text-ink/60">Choose one</span>
        </div>
        <p className="mt-3 font-display text-[1.625rem] leading-none font-semibold tracking-[-0.03em]">President</p>
        <ul className="mt-4 space-y-2">
          {HERO_ROWS.map((row) => (
            <li
              key={row.name}
              className={`flex items-center justify-between rounded-full py-2 pr-2 pl-4 ${row.picked ? "bg-volt" : "bg-ink text-white"}`}
            >
              <span className="min-w-0">
                <span className="block truncate text-sm font-semibold">{row.name}</span>
                <span className={`block text-[0.6875rem] ${row.picked ? "text-ink/60" : "text-white/55"}`}>{row.level}</span>
              </span>
              <span className={`grid size-8 shrink-0 place-items-center rounded-full ${row.picked ? "bg-ink text-volt" : "bg-white/10"}`}>
                {row.picked && <InkTick className="size-4" />}
              </span>
            </li>
          ))}
        </ul>
      </div>

      {/* Results chip, bottom right */}
      <div className="absolute right-2 -bottom-6 rotate-[5deg] rounded-full bg-sand px-4 py-2.5 text-ink shadow-[0_16px_40px_rgb(0_0_0/0.4)] sm:right-6">
        <p className="font-display text-sm font-semibold">Results in seconds</p>
      </div>
    </div>
  );
}

/** The confirmation mark after a vote: a lime disc with a black tick. */
export function InkStamp({ className = "size-24" }: { className?: string }) {
  return (
    <span aria-hidden className={`relative grid place-items-center rounded-full bg-volt text-ink ${className}`}>
      <span className="absolute -inset-3 rounded-full bg-volt/15" />
      <InkTick className="relative size-1/2" />
    </span>
  );
}

/** Empty states: an unmarked ballot slip, drawn in hairlines. */
export function EmptyArt({ className = "h-20" }: { className?: string }) {
  // Three tilted poll cards in the palette, empty.
  return (
    <svg viewBox="0 0 120 96" className={className} aria-hidden>
      <rect x="22" y="22" width="56" height="64" rx="14" fill="#ecdcc8" transform="rotate(-10 50 54)" />
      <rect x="44" y="16" width="56" height="64" rx="14" fill={TERRACOTTA} transform="rotate(8 72 48)" />
      <rect x="32" y="12" width="56" height="64" rx="14" fill="#6fc7a3" />
      <rect x="42" y="50" width="36" height="9" rx="4.5" fill="#0b0b0c" />
      <rect x="42" y="62" width="36" height="9" rx="4.5" fill="#0b0b0c" opacity=".35" />
      <rect x="42" y="24" width="24" height="6" rx="3" fill="#0b0b0c" />
    </svg>
  );
}

/** A department's code set like a register label: mono, on a quiet surface. */
export function DepartmentMark({ code, className = "size-12" }: { code: string; className?: string }) {
  return (
    <span
      aria-hidden
      className={`grid shrink-0 place-items-center rounded-full bg-brand-500 font-display text-[0.6875rem] font-semibold text-white ${className}`}
    >
      {code}
    </span>
  );
}
