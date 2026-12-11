"use client";

import { useLinkStatus } from "next/link";
import type { ReactNode } from "react";

/**
 * Link content that dims while its page is loading, so a tap always gets
 * immediate feedback. Must be rendered inside a next/link <Link>.
 */
export function PendingLabel({ children }: { children: ReactNode }) {
  const { pending } = useLinkStatus();
  return <span className={pending ? "opacity-50 transition-opacity" : "transition-opacity"}>{children}</span>;
}
