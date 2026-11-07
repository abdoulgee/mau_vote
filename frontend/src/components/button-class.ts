function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(" ");
}

// Button styles, shared by <Button> and by links that look like buttons.
// Kept out of the "use client" ui module so server components can use it too.

export type ButtonVariant = "primary" | "dark" | "secondary" | "danger" | "dangerOutline" | "ghost";

const buttonStyles: Record<ButtonVariant, string> = {
  primary: "bg-brand-500 text-white hover:bg-brand-600 active:bg-brand-700",
  dark: "bg-neutral-900 text-white hover:bg-neutral-800 active:bg-neutral-700",
  secondary: "bg-white text-neutral-950 ring-1 ring-inset ring-neutral-300 hover:bg-neutral-50 active:bg-neutral-100",
  danger: "bg-red-700 text-white hover:bg-red-800 active:bg-red-900",
  // Drastic but rare actions (cancel an election): red, without shouting.
  dangerOutline: "bg-white text-red-700 ring-1 ring-inset ring-red-300 hover:bg-red-50 active:bg-red-100",
  ghost: "text-neutral-800 hover:bg-neutral-100 active:bg-neutral-200",
};

// 44px tall on phones (a comfortable touch target), 36px from the sm breakpoint.
const buttonBase =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition-colors sm:min-h-10 sm:px-4 " +
  "focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-50";

/** Button styles for links that act as buttons (navigation, downloads). */
export function buttonClass(variant: ButtonVariant = "primary", className?: string): string {
  return cx(buttonBase, buttonStyles[variant], className);
}

