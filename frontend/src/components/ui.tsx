"use client";

import {
  useState,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

type ButtonVariant = "primary" | "secondary" | "danger" | "dangerOutline" | "ghost";

const buttonStyles: Record<ButtonVariant, string> = {
  primary: "bg-neutral-950 text-white hover:bg-neutral-800 active:bg-neutral-700",
  secondary: "bg-white text-neutral-950 ring-1 ring-inset ring-neutral-300 hover:bg-neutral-50 active:bg-neutral-100",
  danger: "bg-red-700 text-white hover:bg-red-800 active:bg-red-900",
  // Drastic but rare actions (cancel an election): red, without shouting.
  dangerOutline: "bg-white text-red-700 ring-1 ring-inset ring-red-300 hover:bg-red-50 active:bg-red-100",
  ghost: "text-neutral-800 hover:bg-neutral-100 active:bg-neutral-200",
};

// 44px tall on phones (a comfortable touch target), 36px from the sm breakpoint.
const buttonBase =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors sm:min-h-9 sm:px-3.5 " +
  "focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-50";

/** Button styles for links that act as buttons (navigation, downloads). */
export function buttonClass(variant: ButtonVariant = "primary", className?: string): string {
  return cx(buttonBase, buttonStyles[variant], className);
}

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
  "block min-h-11 rounded-lg border-0 bg-white px-3 py-2 text-base text-neutral-950 ring-1 ring-inset ring-neutral-300 sm:min-h-9 sm:text-sm";

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cx(
        FIELD_BASE,
        "w-full placeholder:text-neutral-500 focus:ring-2 focus:ring-inset focus:ring-brand-600 focus:outline-none",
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
    <section className={cx("rounded-xl bg-white ring-1 ring-neutral-300/70", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-neutral-200 px-4 py-4 sm:px-5">
          <div>
            {title && <h2 className="text-base font-semibold text-neutral-950">{title}</h2>}
            {description && <p className="mt-0.5 text-sm text-neutral-600">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </header>
      )}
      {children !== undefined && <div className="px-4 py-4 sm:px-5">{children}</div>}
    </section>
  );
}

type Tone = "green" | "gray" | "red" | "amber" | "blue";

const badgeStyles: Record<Tone, string> = {
  // "green" is the positive tone (elected, open, approved): the palette's blue, solid.
  green: "bg-brand-300 text-neutral-950 ring-brand-400",
  gray: "bg-neutral-100 text-neutral-800 ring-neutral-300",
  red: "bg-red-50 text-red-800 ring-red-600/25",
  amber: "bg-amber-50 text-amber-900 ring-amber-600/25",
  blue: "bg-brand-100 text-brand-900 ring-brand-300",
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
  info: "bg-brand-50 text-brand-950 ring-brand-300",
  warning: "bg-amber-50 text-amber-950 ring-amber-300",
  error: "bg-red-50 text-red-950 ring-red-300",
  success: "bg-brand-100 text-neutral-950 ring-brand-300",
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
      className={cx("rounded-lg px-4 py-3 text-sm ring-1 ring-inset", alertStyles[tone])}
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

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-10 text-sm text-neutral-600" role="status">
      <Spinner /> {label}
    </div>
  );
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
    <div className="rounded-xl bg-white px-4 py-4 ring-1 ring-neutral-300/70">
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
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex gap-2">
      <Input readOnly value={value} aria-label={label} className="font-mono text-xs" onFocus={(e) => e.target.select()} />
      <Button
        type="button"
        variant="secondary"
        onClick={async () => {
          await navigator.clipboard.writeText(value);
          setCopied(true);
          setTimeout(() => setCopied(false), 2000);
        }}
      >
        {copied ? "Copied" : "Copy"}
      </Button>
    </div>
  );
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cx(
        FIELD_BASE,
        "w-full placeholder:text-neutral-500 focus:ring-2 focus:ring-inset focus:ring-brand-600 focus:outline-none",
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
        "w-full pr-8 sm:w-auto sm:max-w-full focus:ring-2 focus:ring-inset focus:ring-brand-600 focus:outline-none",
        className,
      )}
      {...props}
    />
  );
}

/** The MAU VOTE mark: a ballot tick in the palette's blue on black, and the name. */
export function Wordmark({ className, compact = false }: { className?: string; compact?: boolean }) {
  return (
    <span className={cx("inline-flex items-center gap-2 font-bold tracking-tight text-neutral-950", className)}>
      <span aria-hidden className="grid size-7 shrink-0 place-items-center rounded-lg bg-neutral-950">
        <svg viewBox="0 0 20 20" className="size-4 text-brand-300" fill="none" stroke="currentColor" strokeWidth="2.6">
          <path d="M4.5 10.5l3.5 3.5 7.5-8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
      {!compact && <span>MAU VOTE</span>}
    </span>
  );
}
