import type { DepartmentOut } from "@/lib/api";

import { Badge } from "./ui";

export function AccountBadge({ dept }: { dept: DepartmentOut }) {
  if (!dept.is_active) return <Badge tone="gray">Department inactive</Badge>;
  const account = dept.account;
  if (!account) return <Badge tone="red">No account</Badge>;
  if (!account.is_active) return <Badge tone="red">Account disabled</Badge>;
  if (!account.has_password) return <Badge tone="amber">Awaiting setup</Badge>;
  if (account.is_locked) return <Badge tone="amber">Locked</Badge>;
  return <Badge tone="green">Active</Badge>;
}
