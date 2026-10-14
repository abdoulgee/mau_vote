"use client";

import Link from "next/link";
import { useParams } from "next/navigation";

import { PageHeader } from "@/components/ui";
import { VotersTable } from "@/components/voters-table";
import { useElection } from "@/lib/elections";

export default function AdminVotersPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("admin", id);
  return (
    <>
      <Link href={`/admin/elections/${id}`} className="text-sm text-emerald-700 hover:underline">
        ← {election.data?.title ?? "Election"}
      </Link>
      <PageHeader
        title="Voter registry"
        description="Read-only. Reviewing registrations is the department ELCOM's job; revealing contact details and exports are audited."
      />
      <VotersTable area="admin" electionId={id} canReview={false} />
    </>
  );
}
