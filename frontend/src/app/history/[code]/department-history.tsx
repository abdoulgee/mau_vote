"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { HistoryList } from "@/components/history-list";
import { Alert, Loading } from "@/components/ui";
import { api, type HistoryItem } from "@/lib/api";

export function DepartmentHistory() {
  const { code } = useParams<{ code: string }>();
  const history = useQuery({
    queryKey: ["public", "history", code],
    queryFn: () => api<HistoryItem[]>(`/public/departments/${code}/history`),
    retry: false,
  });
  return (
    <>
      <Link href="/" className="text-sm text-brand-700 hover:underline">
        ← MAU VOTE
      </Link>
      <h1 className="mt-4 mb-6 text-3xl font-semibold tracking-tight text-neutral-900">{code.toUpperCase()} election history</h1>
      {history.isPending ? (
        <Loading />
      ) : history.isError ? (
        <Alert tone="error">Department not found.</Alert>
      ) : (
        <HistoryList items={history.data} hrefFor={(item) => `/e/${item.slug}/results`} />
      )}
    </>
  );
}
