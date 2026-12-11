"use client";

import { useParams } from "next/navigation";

import { PageHeader } from "@/components/ui";
import { VotersTable } from "@/components/voters-table";
import { useElection } from "@/lib/elections";

export default function AdminVotersPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("admin", id);
  return (
    <>
      <PageHeader
        back={{ href: `/admin/elections/${id}`, label: election.data?.title ?? "Election" }}
        title="Voter registry"
        description="Read-only. Reviewing registrations is the department ELCOM's job; revealing contact details and exports are audited."
      />
      <VotersTable area="admin" electionId={id} canReview={false} />
    </>
  );
}
