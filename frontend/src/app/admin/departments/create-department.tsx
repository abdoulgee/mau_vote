"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Alert, Button, Card, CopyField, Field, Input } from "@/components/ui";
import { api, ApiError, errorMessage, type DepartmentCreatedOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

function suggestUsername(managementName: string): string {
  return managementName.toUpperCase().replace(/[^A-Z0-9._-]/g, "").slice(0, 32);
}

export function CreateDepartment({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [managementName, setManagementName] = useState("");
  const [username, setUsername] = useState("");
  const [usernameEdited, setUsernameEdited] = useState(false);

  const create = useMutation({
    mutationFn: () =>
      api<DepartmentCreatedOut>("/admin/departments", {
        method: "POST",
        body: { name, code, management_name: managementName, username },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin"] }),
  });

  if (create.isSuccess) {
    const { department, setup_link } = create.data;
    return (
      <Card className="mb-6" title={`${department.code} — ${department.name} created`}>
        <div className="space-y-4">
          <Alert tone="warning" title="Copy this setup link now. It will not be shown again.">
            Give it privately to the {department.management_name} committee (not in a group chat). They
            use it once to choose their own password. It expires {formatDateTime(setup_link.expires_at)}.
          </Alert>
          <CopyField value={setup_link.link} label="Setup link" />
          <p className="text-sm text-slate-600">
            Login username: <strong className="font-mono">{department.account?.username}</strong>
          </p>
          <div className="flex gap-2">
            <Link
              href={`/admin/departments/${department.id}`}
              className="inline-flex rounded-md bg-emerald-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-emerald-800"
            >
              Open department
            </Link>
            <Button variant="secondary" onClick={onClose}>
              Done
            </Button>
          </div>
        </div>
      </Card>
    );
  }

  const fieldError = (code: string) =>
    create.error instanceof ApiError && create.error.code === code ? create.error.message : null;
  const generalError =
    create.isError &&
    !["DEPARTMENT_CODE_TAKEN", "DEPARTMENT_NAME_TAKEN", "USERNAME_TAKEN"].includes(
      (create.error as ApiError).code,
    )
      ? errorMessage(create.error)
      : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  return (
    <Card className="mb-6" title="New department" description="This also creates the department's management (ELCOM) login.">
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" noValidate>
        {generalError && (
          <div className="sm:col-span-2">
            <Alert tone="error">{generalError}</Alert>
          </div>
        )}
        <Field label="Department name" htmlFor="dept-name" error={fieldError("DEPARTMENT_NAME_TAKEN")}>
          <Input id="dept-name" placeholder="Information Technology" value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field
          label="Department code"
          htmlFor="dept-code"
          hint="2–10 letters. Matric numbers must start with this code, e.g. IFT/23U/2032."
          error={fieldError("DEPARTMENT_CODE_TAKEN")}
        >
          <Input
            id="dept-code"
            placeholder="IFT"
            className="uppercase"
            maxLength={10}
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z]/g, ""))}
          />
        </Field>
        <Field label="Management body" htmlFor="dept-mgmt" hint="The association that runs elections, e.g. NAITS.">
          <Input
            id="dept-mgmt"
            placeholder="NAITS"
            value={managementName}
            onChange={(e) => {
              setManagementName(e.target.value);
              if (!usernameEdited) setUsername(suggestUsername(e.target.value));
            }}
          />
        </Field>
        <Field
          label="Login username"
          htmlFor="dept-username"
          hint="Letters, digits, dot, dash or underscore."
          error={fieldError("USERNAME_TAKEN")}
        >
          <Input
            id="dept-username"
            autoCapitalize="none"
            spellCheck={false}
            value={username}
            onChange={(e) => {
              setUsername(e.target.value);
              setUsernameEdited(true);
            }}
          />
        </Field>
        <div className="flex gap-2 sm:col-span-2">
          <Button type="submit" loading={create.isPending} disabled={!name || code.length < 2 || !managementName || !username}>
            Create department
          </Button>
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  );
}
