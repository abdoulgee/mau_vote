"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { api, errorMessage, type ElectionDetail } from "@/lib/api";
import { useRefreshElection, type Area } from "@/lib/elections";
import { formatDateTime, fromLagosInput, toLagosInput } from "@/lib/format";

import { ConfirmDialog } from "./confirm-dialog";
import { Button, Field, Input, Textarea } from "./ui";

type ActionKey = "schedule" | "unschedule" | "open" | "extend" | "close" | "cancel" | "archive" | "delete";

type ActionSpec = {
  label: string;
  title: string;
  confirm: string;
  tone: "primary" | "danger";
  variant: "primary" | "secondary" | "danger" | "dangerOutline";
  needsReason?: boolean;
  /** A reason field that may be left empty. */
  optionalReason?: boolean;
  needsClosingTime?: boolean;
  body: (e: ElectionDetail) => string;
};

const SPECS: Record<ActionKey, ActionSpec> = {
  schedule: {
    label: "Schedule election",
    title: "Schedule this election?",
    confirm: "Schedule",
    tone: "primary",
    variant: "primary",
    body: (e) =>
      (e.opens_at
        ? `Voting will open automatically at ${formatDateTime(e.opens_at)}. `
        : "The election becomes public so students can see the ballot. Voting starts when you press Start voting. ") +
      "Positions, candidates and settings are locked while scheduled; you can unschedule before voting starts to make changes.",
  },
  unschedule: {
    label: "Unschedule",
    title: "Return to draft?",
    confirm: "Unschedule",
    tone: "primary",
    variant: "secondary",
    body: () => "The election goes back to draft so you can edit it. It will not open until you schedule it again.",
  },
  open: {
    label: "Start voting",
    title: "Start voting now?",
    confirm: "Start voting",
    tone: "primary",
    variant: "primary",
    body: (e) =>
      (e.opens_at ? `Voting starts immediately instead of at ${formatDateTime(e.opens_at)}. ` : "Students can vote from now on. ") +
      "Registration closes at the same time. This is recorded in the audit log.",
  },
  extend: {
    label: "Extend voting",
    title: "Extend the closing time",
    confirm: "Extend",
    tone: "primary",
    variant: "secondary",
    needsClosingTime: true,
    body: (e) => `Voting currently closes at ${formatDateTime(e.closes_at)}. Students should be told about the change.`,
  },
  close: {
    label: "Close voting",
    title: "Close voting now?",
    confirm: "Yes, close voting",
    tone: "danger",
    variant: "primary",
    optionalReason: true,
    body: (e) =>
      (e.closes_at ? `Voting is scheduled to close at ${formatDateTime(e.closes_at)}. ` : "") +
      "Nobody can vote after this and it cannot be undone. Counting starts right away.",
  },
  cancel: {
    label: "Cancel election",
    title: "Cancel this election?",
    confirm: "Cancel election",
    tone: "danger",
    variant: "dangerOutline",
    needsReason: true,
    body: () =>
      "Cancelling is permanent. The record is kept for history, but no results will ever be published. Use this only if the election cannot continue fairly.",
  },
  archive: {
    label: "Archive",
    title: "Archive this election?",
    confirm: "Archive",
    tone: "primary",
    variant: "secondary",
    body: () => "The election moves to history and becomes read-only.",
  },
  delete: {
    label: "Delete draft",
    title: "Delete this draft?",
    confirm: "Delete",
    tone: "danger",
    variant: "dangerOutline",
    body: (e) => `“${e.title}”, its positions and candidates will be removed.`,
  },
};

const ORDER: ActionKey[] = ["schedule", "unschedule", "open", "extend", "close", "archive", "cancel", "delete"];

export function LifecycleActions({
  election,
  area,
  notReady = false,
}: {
  election: ElectionDetail;
  area: Area;
  /** The draft still fails readiness checks: show Schedule, but disabled. */
  notReady?: boolean;
}) {
  const router = useRouter();
  const refresh = useRefreshElection(area, election.id);
  const [pending, setPending] = useState<ActionKey | null>(null);
  const [reason, setReason] = useState("");
  const [closingTime, setClosingTime] = useState("");

  const base = `/${area}/elections/${election.id}`;
  const run = useMutation({
    mutationFn: async (action: ActionKey) => {
      if (action === "delete") return api<void>(base, { method: "DELETE" });
      const spec = SPECS[action];
      const body = spec.needsReason
        ? { reason }
        : spec.optionalReason
          ? { reason: reason.trim() || null }
        : spec.needsClosingTime
          ? { closes_at: fromLagosInput(closingTime) }
          : undefined;
      return api<ElectionDetail>(`${base}/${action}`, { method: "POST", body });
    },
    onSuccess: (result, action) => {
      setPending(null);
      if (action === "delete") {
        refresh();
        router.replace(`/${area}/elections`);
      } else {
        refresh(result as ElectionDetail);
      }
    },
  });

  const available = ORDER.filter((key) => election.allowed_actions.includes(key));
  // Routine actions first; the ones that end or destroy something sit apart.
  const RISKY: ActionKey[] = ["cancel", "delete"];
  const routine = available.filter((key) => !RISKY.includes(key));
  const risky = available.filter((key) => RISKY.includes(key));
  if (available.length === 0) return null;

  function start(action: ActionKey) {
    run.reset();
    setReason("");
    setClosingTime(toLagosInput(election.closes_at));
    setPending(action);
  }

  const spec = pending ? SPECS[pending] : null;
  const invalid =
    (spec?.needsReason && reason.trim().length < 5) ||
    (spec?.optionalReason && reason.trim().length > 0 && reason.trim().length < 5) || (spec?.needsClosingTime && !closingTime);

  return (
    <>
      {notReady && available.includes("schedule") && (
        <p className="mb-3 text-sm text-neutral-600">Finish the setup steps above first, then you can schedule.</p>
      )}
      {routine.length > 0 && (
        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
          {routine.map((key) => (
            <Button
              key={key}
              variant={SPECS[key].variant}
              onClick={() => start(key)}
              className="w-full sm:w-auto"
              disabled={key === "schedule" && notReady}
            >
              {SPECS[key].label}
            </Button>
          ))}
        </div>
      )}
      {risky.length > 0 && (
        <div className={`flex flex-col gap-2 sm:flex-row sm:flex-wrap ${routine.length > 0 ? "mt-4 border-t border-neutral-950/[0.06] pt-4" : ""}`}>
          {risky.map((key) => (
            <Button key={key} variant={SPECS[key].variant} onClick={() => start(key)} className="w-full sm:w-auto">
              {SPECS[key].label}
            </Button>
          ))}
        </div>
      )}
      {pending && spec && (
        <ConfirmDialog
          open
          title={spec.title}
          confirmLabel={spec.confirm}
          tone={spec.tone}
          loading={run.isPending}
          error={run.isError ? errorMessage(run.error) : null}
          onConfirm={() => !invalid && run.mutate(pending)}
          onClose={() => setPending(null)}
        >
          <p>{spec.body(election)}</p>
          {spec.needsReason && (
            <Field label="Reason (recorded in the audit log)" htmlFor="action-reason" hint="At least 5 characters.">
              <Textarea id="action-reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
            </Field>
          )}
          {spec.optionalReason && (
            <Field label="Note for the audit log (optional)" htmlFor="action-reason" hint="Leave empty, or write at least 5 characters.">
              <Textarea id="action-reason" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
            </Field>
          )}
          {spec.needsClosingTime && (
            <Field label="New closing time (West Africa Time)" htmlFor="action-close">
              <Input
                id="action-close"
                type="datetime-local"
                value={closingTime}
                onChange={(e) => setClosingTime(e.target.value)}
              />
            </Field>
          )}
          {pending === "schedule" && run.error && "details" in (run.error as object) && (
            <ProblemList error={run.error} />
          )}
        </ConfirmDialog>
      )}
    </>
  );
}

function ProblemList({ error }: { error: unknown }) {
  const problems = (error as { details?: { problems?: string[] } }).details?.problems;
  if (!problems?.length) return null;
  return (
    <ul className="list-disc pl-5 text-sm text-red-700">
      {problems.map((p) => (
        <li key={p}>{p}</li>
      ))}
    </ul>
  );
}
