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
import { Icon, type IconName } from "./icons";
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
    <button
      className={buttonClass(variant, className)}
      disabled={disabled || loading}
      {...props}
    >
      {loading && <Spinner className="size-4" />}
      {children}
    </button>
  );
}

// text-base (16px) below sm: smaller text makes iOS Safari zoom into the field.
const FIELD_BASE =
  "block min-h-11 rounded-xl border-0 bg-white px-3.5 py-2 text-base text-neutral-950 ring-1 ring-inset ring-neutral-300 sm:min-h-10 sm:text-sm";

export function Input({ className, ...props }: ComponentPropsWithRef<"input">) {
  return (
    <input
      className={cx(
        FIELD_BASE,
        "w-full placeholder:text-neutral-500 focus:ring-2 focus:ring-inset focus:ring-brand-500 focus:outline-none",
        "disabled:bg-neutral-100 disabled:text-neutral-600",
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
      <label htmlFor={htmlFor} className="block text-sm font-medium text-neutral-950">
        {label}
      </label>
      {children}
      {error ? (
        <p className="text-sm font-medium text-red-700" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="text-xs text-neutral-600">{hint}</p>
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
    <section className={cx("rounded-2xl bg-white shadow-card", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 px-4 pt-4 sm:px-5 sm:pt-5">
          <div>
            {title && <h2 className="text-base font-semibold text-neutral-950">{title}</h2>}
            {description && <p className="mt-0.5 text-sm text-neutral-600">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </header>
      )}
      {children !== undefined && <div className="px-4 py-4 sm:px-5 sm:pb-5">{children}</div>}
    </section>
  );
}

type Tone = "green" | "gray" | "red" | "amber" | "blue";

const badgeStyles: Record<Tone, string> = {
  // "green" is the positive tone (elected, open, approved): the palette's blue, solid.
  green: "bg-brand-100 text-brand-700 ring-brand-200",
  gray: "bg-neutral-100 text-neutral-700 ring-neutral-200",
  red: "bg-red-50 text-red-800 ring-red-600/25",
  amber: "bg-amber-50 text-amber-900 ring-amber-600/25",
  blue: "bg-brand-50 text-brand-700 ring-brand-100",
};

export function Badge({ tone = "gray", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={cx(
        "inline-flex w-fit items-center rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ring-1 ring-inset",
        badgeStyles[tone],
      )}
    >
      {children}
    </span>
  );
}

const alertStyles: Record<"info" | "warning" | "error" | "success", string> = {
  info: "bg-brand-50 text-brand-950 ring-brand-100",
  warning: "bg-amber-50 text-amber-950 ring-amber-300",
  error: "bg-red-50 text-red-950 ring-red-300",
  success: "bg-brand-100 text-brand-950 ring-brand-200",
};

export function Alert({
  tone = "info",
  title,
  children,
}: {
  tone?: keyof typeof alertStyles;
  title?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div
      className={cx("rounded-xl px-4 py-3 text-sm ring-1 ring-inset", alertStyles[tone])}
      role={tone === "error" ? "alert" : "status"}
    >
      {title && <p className="font-semibold">{title}</p>}
      {children && <div className={title ? "mt-1" : undefined}>{children}</div>}
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <svg className={cx("animate-spin", className ?? "size-5")} viewBox="0 0 24 24" fill="none" aria-hidden>
      <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" className="opacity-25" />
      <path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

/** Shimmering placeholder lines while something loads (label for screen readers). */
export function Loading({ label = "Loading…" }: { label?: string }) {
  return <LinesSkeleton label={label} />;
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-5 flex flex-col gap-3 sm:mb-6 sm:flex-row sm:items-end sm:justify-between sm:gap-4">
      <div className="min-w-0">
        <h1 className="text-xl font-semibold tracking-tight text-neutral-950 sm:text-2xl">{title}</h1>
        {description && <p className="mt-1 text-sm text-neutral-600">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2 [&>*]:flex-1 sm:[&>*]:flex-none">{actions}</div>}
    </div>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-2xl bg-white px-4 py-4 shadow-card">
      <p className="text-sm text-neutral-600">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-neutral-950">{value}</p>
      {hint && <p className="mt-1 text-xs text-neutral-600">{hint}</p>}
    </div>
  );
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
      <span>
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
      <Input ref={field} readOnly value={value} aria-label={label} className="font-mono text-xs" onFocus={(e) => e.target.select()} />
      <Button
        type="button"
        variant="secondary"
        onClick={async () => {
          const ok = await copyText(value);
          // Copying can be unavailable (plain-http pages): select the text instead.
          if (!ok) field.current?.select();
          setState(ok ? "copied" : "manual");
          setTimeout(() => setState("idle"), 2500);
        }}
      >
        {state === "copied" ? "Copied" : state === "manual" ? "Select & copy" : "Copy"}
      </Button>
    </div>
  );
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cx(
        FIELD_BASE,
        "w-full placeholder:text-neutral-500 focus:ring-2 focus:ring-inset focus:ring-brand-500 focus:outline-none",
        className,
      )}
      {...props}
    />
  );
}

export function Select({ className, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cx(
        FIELD_BASE,
        "w-full pr-8 sm:w-auto sm:max-w-full focus:ring-2 focus:ring-inset focus:ring-brand-500 focus:outline-none",
        className,
      )}
      {...props}
    />
  );
}

/** The MAU VOTE logo and name. */
export function Wordmark({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <span className={cx("inline-flex items-center gap-2 font-bold tracking-tight text-neutral-950", className)}>
      <LogoMark className="size-8 shrink-0" />
      {!compact && <span>MAU VOTE</span>}
    </span>
  );
}

function partOfDay(): string {
  // Students and committees are in Nigeria: greet by Lagos time, not the device's.
  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hourCycle: "h23", timeZone: "Africa/Lagos" }).format(new Date()));
  return hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}

/** Page opener: "Good morning, <name>", with a badge (department mark, avatar…) on the right. */
export function Greeting({ name, subtitle, badge }: { name: string; subtitle?: ReactNode; badge?: ReactNode }) {
  return (
    <div className="mb-5 flex items-center justify-between gap-4 sm:mb-6">
      <div className="min-w-0">
        <p className="text-lg text-neutral-700 sm:text-xl">{partOfDay()},</p>
        <h1 className="truncate text-2xl font-semibold tracking-tight text-neutral-950 sm:text-3xl">{name}</h1>
        {subtitle && <p className="mt-1 text-sm text-neutral-600">{subtitle}</p>}
      </div>
      {badge}
    </div>
  );
}

/** Charcoal headline card with a round arrow link, for the one thing that matters now. */
export function SummaryCard({
  title,
  subtitle,
  href,
  linkLabel,
  children,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  href?: string;
  linkLabel?: string;
  children?: ReactNode;
}) {
  return (
    <section className="rounded-3xl bg-neutral-900 p-5 text-white sm:p-6">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="text-lg font-semibold">{title}</h2>
          {subtitle && <div className="mt-1 text-sm text-neutral-400">{subtitle}</div>}
        </div>
        {href && (
          <Link
            href={href}
            aria-label={linkLabel ?? "Open"}
            className="grid size-11 shrink-0 place-items-center rounded-full bg-white/10 text-white transition-colors hover:bg-white/20"
          >
            <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
              <path d="M9 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </Link>
        )}
      </div>
      {children && <div className="mt-5">{children}</div>}
    </section>
  );
}

/** Section title with an optional "See all" style link on the right. */
export function SectionHeader({ title, href, linkLabel = "See all" }: { title: ReactNode; href?: string; linkLabel?: string }) {
  return (
    <div className="mb-3 flex items-baseline justify-between gap-3">
      <h2 className="text-lg font-semibold text-neutral-950">{title}</h2>
      {href && (
        <Link href={href} className="text-sm font-medium text-brand-500 hover:underline">
          {linkLabel}
        </Link>
      )}
    </div>
  );
}

/** Friendly empty list: a small illustration, what is missing, and what to do. */
export function EmptyState({ title, text, children }: { title: string; text?: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-4 py-8 text-center">
      <EmptyArt className="h-24" />
      <p className="mt-2 font-medium text-neutral-900">{title}</p>
      {text && <p className="mt-1 max-w-sm text-sm text-neutral-600">{text}</p>}
      {children && <div className="mt-4">{children}</div>}
    </div>
  );
}

/** A large icon tile for a common task (dashboards). */
export function QuickAction({ href, icon, label }: { href: string; icon: IconName; label: string }) {
  return (
    <Link
      href={href}
      className="flex flex-col items-center gap-1.5 rounded-2xl bg-white px-1 py-3 text-xs font-medium text-neutral-800 shadow-card transition hover:-translate-y-px active:bg-neutral-50 sm:text-sm"
    >
      <span className="grid size-10 place-items-center rounded-xl bg-brand-50 text-brand-500">
        <Icon name={icon} />
      </span>
      {label}
    </Link>
  );
}
