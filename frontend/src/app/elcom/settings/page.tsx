"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { MatricCodes } from "@/components/matric-codes";
import { Alert, Button, Card, Loading, PageHeader } from "@/components/ui";
import { api, errorMessage, type ElcomDepartmentOut } from "@/lib/api";

const KEY = ["elcom", "department"];

export default function DepartmentSettingsPage() {
  const department = useQuery({ queryKey: KEY, queryFn: () => api<ElcomDepartmentOut>("/elcom/department") });
  return (
    <>
      <PageHeader title="Department settings" />
      {department.isError ? (
        <Alert tone="error">{errorMessage(department.error)}</Alert>
      ) : !department.data ? (
        <Loading />
      ) : (
        <CodesForm department={department.data} />
      )}
    </>
  );
}

function CodesForm({ department }: { department: ElcomDepartmentOut }) {
  const queryClient = useQueryClient();
  const [extra, setExtra] = useState<string[]>(department.extra_codes);
  const dirty = extra.join(",") !== department.extra_codes.join(",");

  const save = useMutation({
    mutationFn: () =>
      api<ElcomDepartmentOut>("/elcom/department/codes", { method: "PUT", body: { extra_codes: extra } }),
    onSuccess: (updated) => {
      queryClient.setQueryData(KEY, updated);
      void queryClient.invalidateQueries({ queryKey: ["elcom", "dashboard"] });
    },
  });

  return (
    <div className="max-w-3xl space-y-4">
      <Card
        title="Matric codes"
        description={`Students of ${department.name} have matric numbers that start with one of these codes.`}
      >
        <MatricCodes own={department.code} extra={extra} onChange={setExtra} />
        <p className="mt-4 text-[0.8125rem] text-neutral-600">
          New elections start with these codes. Elections you already created keep their own list, which you can
          change in each election&apos;s settings while it is a draft. To change {department.code} itself, ask the
          System Admin.
        </p>
      </Card>

      {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
      <div className="flex items-center gap-3">
        <Button loading={save.isPending} disabled={!dirty} onClick={() => save.mutate()}>
          Save codes
        </Button>
        {dirty ? (
          <span className="text-sm text-neutral-600">You have unsaved changes.</span>
        ) : (
          save.isSuccess && <span className="text-sm text-neutral-600">Saved</span>
        )}
      </div>
    </div>
  );
}
