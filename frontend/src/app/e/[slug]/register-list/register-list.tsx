"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";

import { Alert, BackLink, Input, Loading } from "@/components/ui";
import { api } from "@/lib/api";
import type { components } from "@/lib/api-schema";

export function RegisterList() {
  const { slug } = useParams<{ slug: string }>();
  const [q, setQ] = useState("");
  const list = useQuery({
    queryKey: ["public", "register-list", slug],
    queryFn: () => api<components["schemas"]["PublicRegisterOut"]>(`/public/elections/${slug}/register-list`),
    retry: false,
  });
  return (
    <>
      <BackLink href={`/e/${slug}`}>Election page</BackLink>
      <h1 className="mt-6 font-display text-[1.875rem] leading-[1.08] font-semibold tracking-[-0.03em] text-neutral-950">Approved voters</h1>
      {list.isPending ? (
        <Loading />
      ) : list.isError ? (
        <div className="mt-4">
          <Alert tone="info">The ELCOM has not published the voter list.</Alert>
        </div>
      ) : (
        <>
          <p className="mt-2 text-sm text-neutral-600">
            {list.data.matrics.length} matric numbers are approved to vote in {list.data.election_title}. If you see a matric number that
            does not belong to a real student of the department, or your own number is missing, tell your ELCOM before voting starts.
          </p>
          <Input className="mt-4" type="search" placeholder="Find a matric number" aria-label="Find a matric number" value={q} onChange={(e) => setQ(e.target.value)} />
          <ul className="mt-4 grid grid-cols-2 gap-2 font-mono text-sm tabular-nums sm:grid-cols-3">
            {list.data.matrics
              .filter((m) => m.toLowerCase().includes(q.trim().toLowerCase()))
              .map((m) => (
                <li key={m} className="rounded-full bg-surface px-4 py-2.5 text-neutral-950 shadow-card">
                  {m}
                </li>
              ))}
          </ul>
        </>
      )}
    </>
  );
}
