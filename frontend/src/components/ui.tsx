"use client";

import Link from "next/link";
import {
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type ComponentPropsWithRef,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

import { copyText } from "@/lib/clipboard";

import { buttonClass, type ButtonVariant } from "./button-class";
import { Icon } from "./icons";
import { EmptyArt, LogoMark } from "./illustrations";
import { LinesSkeleton } from "./skeletons";

function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

export { buttonClass, type ButtonVariant } from "./button-class";

export function Button({
  variant = "primary",
  loading = false,
  className,
  children,
  disabled,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; loading?: boolean }) {
  return (
    <button className={buttonClass(variant, className)} disabled={disabled || loading} {...props}>
      {loading && <Spinner className="size-4" />}
      {children}
    </button>
  );
}

// text-base (16px) below sm: smaller text makes iOS Safari zoom into the field.
const FIELD_BASE =
  "block min-h-12 rounded-2xl border-0 bg-neutral-50 px-4 py-2.5 text-base text-neutral-950 sm:min-h-11 sm:text-sm " +
  "shadow-[inset_0_0_0_1px_color-mix(in_srgb,var(--color-neutral-950)_8%,transparent)] transition-shadow duration-150 " +
  "hover:shadow-[inset_0_0_0_1px_color-mix(in_srgb,var(--color-neutral-950)_18%,transparent)] focus:shadow-[inset_0_0_0_2px_var(--color-brand-500)] focus:outline-none " +
  "aria-[invalid=true]:shadow-[inset_0_0_0_1.5px_var(--color-red-600)]";

export function Input({ className, ...props }: ComponentPropsWithRef<"input">) {
  return (
    <input
      className={cx(
        FIELD_BASE,
        "w-full placeholder:text-neutral-400 disabled:bg-neutral-100 disabled:text-neutral-600",
        className,
      )}
      {...props}
    />
  );
}

export function Field({
  label,
  htmlFor,
  hint,
  error,
  children,
}: {
  label: string;
  htmlFor: string;
  hint?: ReactNode;
  error?: string | null;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-semibold text-neutral-900">
        {label}
      </label>
      {children}
      {error ? (
        <p className="text-sm text-red-700" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="text-[0.8125rem] text-neutral-600">{hint}</p>
      ) : null}
    </div>
  );
}

export function Card({
  title,
  description,
  actions,
  children,
  className,
}: {
  title?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <section className={cx("rounded-[28px] bg-surface shadow-card", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-5 pt-5 sm:px-6 sm:pt-6">
          <div className="min-w-0">
            {title && <h2 className="font-display text-base font-semibold tracking-[-0.01em] text-neutral-950">{title}</h2>}
            {description && <p className="mt-1 text-sm text-neutral-600">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      {children !== undefined && <div className="px-5 py-5 sm:px-6 sm:pb-6">{children}</div>}
    </section>
  );
}

type Tone = "green" | "gray" | "red" | "amber" | "blue";

// Solid pills in the reference palette: lime = live/positive, blue = scheduled,
// citron = waiting on the ELCOM, coral = cancelled or refused.
const badgeStyles: Record<Tone, string> = {
  green: "bg-volt text-ink",
  blue: "bg-brand-500 text-white",
  amber: "bg-citron text-ink",
  red: "bg-coral text-ink",
  gray: "bg-neutral-950/[0.08] text-neutral-800",
};

export function Badge({ tone = "gray", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={cx(
        "inline-flex w-fit items-center rounded-full px-2.5 py-1 text-xs leading-none font-semibold whitespace-nowrap",
        badgeStyles[tone],
      )}
    >
      {children}
    </span>
  );
}

const alertStyles = {
  info: { box: "bg-surface text-neutral-800 shadow-card", icon: "text-brand-600", name: "info" },
  warning: { box: "bg-amber-50 text-amber-950 shadow-[inset_0_0_0_1px_rgb(217_119_6/0.25)]", icon: "text-amber-700", name: "alert" },
  error: { box: "bg-red-50 text-red-950 shadow-[inset_0_0_0_1px_rgb(220_38_38/0.22)]", icon: "text-red-700", name: "alert" },
  success: { box: "bg-emerald-50 text-emerald-950 shadow-[inset_0_0_0_1px_rgb(5_150_105/0.22)]", icon: "text-emerald-700", name: "check" },
} as const;

export function Alert({
  tone = "info",
  title,
  children,
}: {
  tone?: keyof typeof alertStyles;
  title?: ReactNode;
  children?: ReactNode;
}) {
  const style = alertStyles[tone];
  return (
    <div className={cx("flex gap-3 rounded-2xl px-4 py-3.5 text-sm", style.box)} role={tone === "error" ? "alert" : "status"}>
      <Icon name={style.name} className={cx("mt-px size-[18px] shrink-0", style.icon)} />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={title ? "mt-0.5 opacity-90" : undefined}>{children}</div>}
      </div>
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <svg className={cx("animate-spin", className ?? "size-5")} viewBox="0 0 24 24" fill="none" aria-hidden>
      <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="2.5" className="opacity-25" />
      <path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  );
}

/** Placeholder lines while something loads (label for screen readers). */
export function Loading({ label = "Loading…" }: { label?: string }) {
  return <LinesSkeleton label={label} />;
}

/** "‹ Election page": a round back button with its label, above a page title. */
export function BackLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link href={href} className="group inline-flex min-h-10 items-center gap-2.5 text-sm font-medium text-neutral-600 transition-colors hover:text-neutral-950 print:hidden">
      <span className="grid size-9 place-items-center rounded-full bg-neutral-950/[0.06] text-neutral-950 transition-colors group-hover:bg-neutral-950/[0.1]">
        <Icon name="back" className="size-4" />
      </span>
      {children}
    </Link>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  back,
  meta,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  back?: { href: string; label: string };
  /** A small line above the title: the context (department, election…). */
  meta?: ReactNode;
}) {
  return (
    <div className="mb-6 sm:mb-8">
      {back && (
        <div className="mb-3">
          <BackLink href={back.href}>{back.label}</BackLink>
        </div>
      )}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          {meta && <p className="mb-2 text-sm font-medium text-neutral-600">{meta}</p>}
          <h1 className="font-display text-[1.75rem] leading-[1.1] font-semibold tracking-[-0.025em] text-neutral-950 sm:text-[2.125rem]">{title}</h1>
          {description && <p className="mt-2 max-w-2xl text-[0.9375rem] text-neutral-600">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2 [&>*]:flex-1 sm:[&>*]:flex-none">{actions}</div>}
      </div>
    </div>
  );
}

type StatTone = "plain" | "blue" | "volt";

const statStyles: Record<StatTone, { box: string; label: string; hint: string }> = {
  plain: { box: "bg-surface text-neutral-950 shadow-card", label: "text-neutral-600", hint: "text-neutral-500" },
  blue: { box: "bg-brand-500 text-white", label: "text-white/75", hint: "text-white/70" },
  volt: { box: "bg-volt text-ink", label: "text-ink/70", hint: "text-ink/60" },
};

/** A stat tile, after PingPoll's "Views 241": a label over a big figure. Use inside <StatGroup>. */
export function Stat({
  label,
  value,
  hint,
  tone = "plain",
  className,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: StatTone;
  className?: string;
}) {
  const style = statStyles[tone];
  return (
    <div className={cx("min-w-0 rounded-3xl px-5 py-4", style.box, className)}>
      <dt className={cx("truncate text-[0.8125rem] font-medium", style.label)}>{label}</dt>
      <dd className="mt-1.5 font-display text-[1.75rem] leading-none font-semibold tracking-[-0.02em] tabular-nums">{value}</dd>
      {hint && <dd className={cx("mt-2 text-xs font-medium", style.hint)}>{hint}</dd>}
    </div>
  );
}

/** Stat tiles side by side. */
export function StatGroup({ children, className }: { children: ReactNode; className?: string }) {
  return <dl className={cx("grid grid-cols-2 gap-3 sm:auto-cols-fr sm:grid-flow-col sm:grid-cols-none", className)}>{children}</dl>;
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="flex flex-col gap-3 pt-4 text-sm text-neutral-600 sm:flex-row sm:items-center sm:justify-between">
      <span className="tabular-nums">
        {total} {total === 1 ? "entry" : "entries"} · page {page} of {pages}
      </span>
      <div className="flex gap-2 [&>*]:flex-1 sm:[&>*]:flex-none">
        <Button variant="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Previous
        </Button>
        <Button variant="secondary" disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next
        </Button>
      </div>
    </div>
  );
}

export function CopyField({ value, label }: { value: string; label: string }) {
  const [state, setState] = useState<"idle" | "copied" | "manual">("idle");
  const field = useRef<HTMLInputElement>(null);
  return (
    <div className="flex gap-2">
      <Input ref={field} readOnly value={value} aria-label={label} className="font-mono text-xs sm:text-xs" onFocus={(e) => e.target.select()} />
      <Button
        type="button"
        variant="secondary"
        className="shrink-0"
        onClick={async () => {
          const ok = await copyText(value);
          // Copying can be unavailable (plain-http pages): select the text instead.
          if (!ok) field.current?.select();
          setState(ok ? "copied" : "manual");
          setTimeout(() => setState("idle"), 2500);
        }}
      >
        <Icon name={state === "copied" ? "check" : "copy"} className="size-4" />
        {state === "copied" ? "Copied" : state === "manual" ? "Select & copy" : "Copy"}
      </Button>
    </div>
  );
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea className={cx(FIELD_BASE, "w-full placeholder:text-neutral-400", className)} {...props} />;
}

export function Select({ className, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return <select className={cx(FIELD_BASE, "w-full pr-8 sm:w-auto sm:max-w-full", className)} {...props} />;
}

/** The MAU VOTE logo and name. */
export function Wordmark({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <span className={cx("inline-flex items-center gap-2.5 font-display text-[0.9375rem] font-semibold tracking-[-0.01em] text-neutral-950", className)}>
      <LogoMark className="size-8 shrink-0" />
      {!compact && <span>MAU VOTE</span>}
    </span>
  );
}

/** Section title with an optional link on the right. */
export function SectionHeader({ title, href, linkLabel = "See all" }: { title: ReactNode; href?: string; linkLabel?: string }) {
  return (
    <div className="mb-3 flex items-baseline justify-between gap-3">
      <h2 className="font-display text-lg font-semibold tracking-[-0.01em] text-neutral-950">{title}</h2>
      {href && (
        <Link href={href} className="text-sm font-semibold text-brand-600 hover:text-brand-800">
          {linkLabel}
        </Link>
      )}
    </div>
  );
}

/** An empty list: a quiet drawing, what is missing, and what to do. */
export function EmptyState({ title, text, children }: { title: string; text?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-4 py-10 text-center">
      <EmptyArt className="h-16" />
      <p className="mt-4 font-display font-semibold text-neutral-950">{title}</p>
      {text && <p className="mt-1 max-w-sm text-sm text-neutral-600">{text}</p>}
      {children && <div className="mt-5">{children}</div>}
    </div>
  );
}

/** Label/value rows in a card (summaries, department details). */
export function DetailList({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="divide-y divide-neutral-950/[0.06] text-sm">
      {items.map((item) => (
        <div key={item.label} className="grid gap-1 py-3 first:pt-0 last:pb-0 sm:grid-cols-[11rem_1fr] sm:gap-4">
          <dt className="text-neutral-600">{item.label}</dt>
          <dd className="min-w-0 text-neutral-950">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
