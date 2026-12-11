"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";

import { HistoryList } from "@/components/history-list";
import { Alert, Loading, PageHeader } from "@/components/ui";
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
      <PageHeader back={{ href: "/", label: "All elections" }} meta={<span className="font-mono">{code.toUpperCase()}</span>} title="Election history" />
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
