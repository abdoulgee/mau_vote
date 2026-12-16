function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

// Button styles, shared by <Button> and by links that look like buttons.
// Kept out of the "use client" ui module so server components can use it too.
// Pills throughout, after the Hatypo Studio references (see globals.css).

export type ButtonVariant = "primary" | "light" | "dark" | "secondary" | "danger" | "dangerOutline" | "ghost";

const buttonStyles: Record<ButtonVariant, string> = {
  // MAU terracotta: the one action that moves the task forward.
  primary: "bg-brand-500 text-white hover:bg-[#a7522b] active:bg-[#8c4524]",
  // White pill: the main action on black screens.
  light: "bg-white text-ink hover:bg-neutral-200 active:bg-neutral-300 [.theme-dark_&]:hover:bg-[#e8e8ea]",
  dark: "bg-ink text-white hover:bg-neutral-800 active:bg-neutral-700",
  secondary:
    "bg-surface text-neutral-950 shadow-[0_0_0_1px_color-mix(in_srgb,var(--color-neutral-950)_14%,transparent)] hover:bg-neutral-50 active:bg-neutral-200",
  danger: "bg-red-600 text-white hover:bg-red-700 active:bg-red-800",
  // Drastic but rare actions (cancel an election): red text on a quiet pill.
  dangerOutline: "bg-surface text-red-600 shadow-[0_0_0_1px_color-mix(in_srgb,var(--color-red-600)_35%,transparent)] hover:bg-red-50",
  ghost: "text-neutral-700 hover:bg-neutral-950/[0.06] hover:text-neutral-950 active:bg-neutral-950/[0.1]",
};

// 48px tall on phones (a comfortable touch target), 44px from the sm breakpoint.
const buttonBase =
  "inline-flex min-h-12 select-none items-center justify-center gap-2 rounded-full px-5 py-2 text-[0.9375rem] font-semibold whitespace-nowrap " +
  "transition-[background-color,color,box-shadow,transform] duration-150 active:scale-[0.97] sm:min-h-11 sm:text-sm " +
  "focus-visible:outline-2 focus-visible:outline-offset-2 disabled:pointer-events-none disabled:opacity-40";

/** Button styles for links that act as buttons (navigation, downloads). */
export function buttonClass(variant: ButtonVariant = "primary", className?: string): string {
  return cx(buttonBase, buttonStyles[variant], className);
}
