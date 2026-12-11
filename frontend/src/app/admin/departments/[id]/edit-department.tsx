"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Alert, Button, Card, Field, Input } from "@/components/ui";
import { api, errorMessage, type DepartmentOut, type DepartmentUpdate } from "@/lib/api";

export function EditDepartment({ department }: { department: DepartmentOut }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(department.name);
  const [code, setCode] = useState(department.code);
  const [managementName, setManagementName] = useState(department.management_name);
  const [useDefaultPattern, setUseDefaultPattern] = useState(department.matric_pattern === null);
  const [pattern, setPattern] = useState(department.matric_pattern ?? department.effective_matric_pattern);

  const changes: DepartmentUpdate = {};
  if (name.trim() !== department.name) changes.name = name;
  if (code !== department.code) changes.code = code;
  if (managementName.trim() !== department.management_name) changes.management_name = managementName;
  const newPattern = useDefaultPattern ? null : pattern.trim();
  if (newPattern !== department.matric_pattern) changes.matric_pattern = newPattern;
  const dirty = Object.keys(changes).length > 0;

  const save = useMutation({
    mutationFn: () => api<DepartmentOut>(`/admin/departments/${department.id}`, { method: "PATCH", body: changes }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["admin", "department", department.id], updated);
      queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  return (
    <Card title="Details">
      <form onSubmit={submit} className="space-y-4" noValidate>
        {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
        {save.isSuccess && !dirty && <Alert tone="success">Saved.</Alert>}
        <Field label="Department name" htmlFor="edit-name">
          <Input id="edit-name" value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Department code" htmlFor="edit-code">
          <Input
            id="edit-code"
            maxLength={10}
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z]/g, ""))}
          />
        </Field>
        {code !== department.code && (
          <Alert tone="warning">
            Changing the code changes which matric numbers <strong>future</strong> elections accept. Existing
            elections keep the code they were created with.
          </Alert>
        )}
        <Field label="Management body" htmlFor="edit-mgmt">
          <Input id="edit-mgmt" value={managementName} onChange={(e) => setManagementName(e.target.value)} />
        </Field>

        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-neutral-800">Matric number format</legend>
          <label className="flex items-center gap-2 text-sm text-neutral-700">
            <input
              type="checkbox"
              className="size-4 accent-brand-700"
              checked={useDefaultPattern}
              onChange={(e) => setUseDefaultPattern(e.target.checked)}
            />
            Use the university default (accepts IFT/23U/1234 and AGR/23U/21U/4174 styles)
          </label>
          {!useDefaultPattern && (
            <Field
              label="Custom pattern"
              htmlFor="edit-pattern"
              hint="Advanced: a regular expression anchored with ^ and $ containing a (?P<dept>…) group."
            >
              <Input
                id="edit-pattern"
                className="font-mono text-xs"
                value={pattern}
                onChange={(e) => setPattern(e.target.value)}
              />
            </Field>
          )}
        </fieldset>

        <Button type="submit" loading={save.isPending} disabled={!dirty}>
          Save changes
        </Button>
      </form>
    </Card>
  );
}
