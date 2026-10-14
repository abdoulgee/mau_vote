"use client";

import { useQuery } from "@tanstack/react-query";

import { HistoryList } from "@/components/history-list";
import { Alert, Loading, PageHeader } from "@/components/ui";
import { api, errorMessage, type HistoryItem } from "@/lib/api";

export default function ElcomHistoryPage() {
  const history = useQuery({ queryKey: ["elcom", "history"], queryFn: () => api<HistoryItem[]>("/elcom/history") });
  return (
    <>
      <PageHeader title="Election history" description="Past elections, their winners and turnout." />
      {history.isPending ? (
        <Loading />
      ) : history.isError ? (
        <Alert tone="error">{errorMessage(history.error)}</Alert>
      ) : (
        <HistoryList items={history.data} hrefFor={(item) => `/elcom/elections/${item.election_id}/results`} />
      )}
    </>
  );
}
