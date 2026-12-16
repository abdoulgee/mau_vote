"use client";

import { useState } from "react";

import { Icon } from "@/components/icons";
import { Button, Input } from "@/components/ui";

// Codes accepted besides the department's own code (e.g. a renamed department's old code).
// The server allows the same number for a department and for each election.
export const MAX_EXTRA_CODES = 3;

export function MatricCodes({ own, extra, onChange }: { own: string; extra: string[]; onChange: (codes: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const code = draft.trim().toUpperCase();
  const valid = /^[A-Z]{2,10}$/.test(code);
  const duplicate = code === own || extra.includes(code);
  const full = extra.length >= MAX_EXTRA_CODES;

  function add() {
    if (!valid || duplicate || full) return;
    onChange([...extra, code]);
    setDraft("");
  }

  return (
    <div>
      <p className="text-sm font-medium text-neutral-900">Accepted matric codes</p>
      <p className="mt-0.5 text-[0.8125rem] text-neutral-600">
        {own} is always accepted. Optionally add up to {MAX_EXTRA_CODES} more, e.g. an old code if the department was renamed.
      </p>
      <ul className="mt-3 flex flex-wrap gap-2" aria-label="Accepted codes">
   
        {extra.map((c) => (
          <li key={c} className="inline-flex h-9 items-center gap-1 rounded-full bg-neutral-100 pr-1 pl-3.5 font-mono text-sm text-neutral-900 ring-1 ring-neutral-950/[0.08]">
            {c}
            <button
              type="button"
              onClick={() => onChange(extra.filter((x) => x !== c))}
              className="grid size-7 place-items-center rounded-full text-neutral-500 hover:bg-neutral-950/[0.06] hover:text-neutral-900"
              aria-label={`Remove ${c}`}
            >
              <Icon name="x" className="size-3.5" />
            </button>
          </li>
        ))}
      </ul>
      {!full ? (
        <div className="mt-3 flex max-w-sm gap-2">
          <Input
            aria-label="New matric code"
            placeholder="e.g. INT"
            maxLength={10}
            className="font-mono uppercase"
            value={draft}
            onChange={(e) => setDraft(e.target.value.replace(/[^A-Za-z]/g, ""))}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                add();
              }
            }}
          />
          <Button type="button" variant="secondary" onClick={add} disabled={!valid || duplicate}>
            Add code
          </Button>
        </div>
      ) : (
        <p className="mt-3 text-[0.8125rem] text-neutral-600">You have added the maximum of {MAX_EXTRA_CODES} extra codes.</p>
      )}
      {duplicate && code && <p className="mt-1.5 text-[0.8125rem] text-red-700">{code} is already in the list.</p>}
    </div>
  );
}
