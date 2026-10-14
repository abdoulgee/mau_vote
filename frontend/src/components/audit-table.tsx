"use client";

import type { AuditLogOut } from "@/lib/api";
import { formatDateTime, humanizeAction } from "@/lib/format";

function summarize(entry: AuditLogOut): string | null {
  const meta = entry.metadata as Record<string, unknown>;
  if (entry.action === "department.code_changed") return `${meta.before} → ${meta.after}`;
  if (entry.action === "department.updated" && meta.changes && typeof meta.changes === "object") {
    return `Changed: ${Object.keys(meta.changes).join(", ").replaceAll("_", " ")}`;
  }
  if (typeof meta.sessions_revoked === "number" && meta.sessions_revoked > 0) {
    return `${meta.sessions_revoked} session(s) signed out`;
  }
  if (typeof meta.consecutive_failures === "number") {
    return `${meta.consecutive_failures} consecutive failure(s)${meta.locked ? ", account locked" : ""}`;
  }
  if (typeof meta.device === "string") return meta.device;
  return null;
}

export function AuditTable({
  entries,
  showDepartment = false,
  showIp = false,
}: {
  entries: AuditLogOut[];
  showDepartment?: boolean;
  showIp?: boolean;
}) {
  if (entries.length === 0) {
    return <p className="py-6 text-sm text-slate-500">No activity recorded yet.</p>;
  }
  return (
    <div className="-mx-5 overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead className="text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th className="px-5 py-2 font-medium">When</th>
            <th className="px-5 py-2 font-medium">Action</th>
            <th className="px-5 py-2 font-medium">By</th>
            {showDepartment && <th className="px-5 py-2 font-medium">Dept.</th>}
            {showIp && <th className="px-5 py-2 font-medium">IP</th>}
            <th className="px-5 py-2 font-medium">Details</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {entries.map((entry) => (
            <tr key={entry.id} className="align-top">
              <td className="whitespace-nowrap px-5 py-2.5 text-slate-600">{formatDateTime(entry.occurred_at)}</td>
              <td className="px-5 py-2.5 font-medium text-slate-900">{humanizeAction(entry.action)}</td>
              <td className="px-5 py-2.5 text-slate-700">
                {entry.actor_username ?? (entry.actor_type === "SYSTEM" ? "System" : "—")}
              </td>
              {showDepartment && <td className="px-5 py-2.5 text-slate-700">{entry.department_code ?? "—"}</td>}
              {showIp && <td className="px-5 py-2.5 font-mono text-xs text-slate-500">{entry.ip_address ?? "—"}</td>}
              <td className="px-5 py-2.5 text-slate-600">{summarize(entry) ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
