"use client";

import { useLinkStatus } from "next/link";
import type { ReactNode } from "react";

/**
 * Link content that pulses while its page is loading, so a tap always gets
 * immediate feedback. Must be rendered inside a next/link <Link>.
 */
export function PendingLabel({ children }: { children: ReactNode }) {
  const { pending } = useLinkStatus();
  return <span className={pending ? "animate-pulse opacity-60" : undefined}>{children}</span>;
}
