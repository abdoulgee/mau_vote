"use client";

import { ChangePasswordCard, SessionsCard, TwoFactorCard } from "@/components/account-security";
import { PageHeader } from "@/components/ui";

export default function ElcomProfilePage() {
  return (
    <>
      <PageHeader title="Profile & security" />
      <div className="grid gap-6 xl:grid-cols-2">
        <TwoFactorCard />
        <ChangePasswordCard />
        <SessionsCard shared />
      </div>
    </>
  );
}
