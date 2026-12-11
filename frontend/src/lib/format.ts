// All timestamps are stored in UTC and shown in West Africa Time.
const TIME_ZONE = "Africa/Lagos";

const parts = new Intl.DateTimeFormat("en-GB", {
  timeZone: TIME_ZONE,
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function pick(value: string | Date) {
  const out: Record<string, string> = {};
  for (const p of parts.formatToParts(typeof value === "string" ? new Date(value) : value)) out[p.type] = p.value;
  return out;
}

/** dd/mm/yyyy in West Africa Time. */
export function formatDate(value: string | Date | null | undefined): string {
  if (!value) return "—";
  const p = pick(value);
  return `${p.day}/${p.month}/${p.year}`;
}

/** dd/mm/yyyy, HH:mm in West Africa Time. */
export function formatDateTime(value: string | Date | null | undefined): string {
  if (!value) return "—";
  const p = pick(value);
  return `${p.day}/${p.month}/${p.year}, ${p.hour}:${p.minute}`;
}

export function formatRelative(value: string | null | undefined): string {
  if (!value) return "never";
  const seconds = Math.round((Date.now() - new Date(value).getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return formatDateTime(value);
}

/** "department.code_changed" -> "Department code changed" */
export function humanizeAction(action: string): string {
  const text = action.replace(/[._]/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// Lagos has no daylight saving: West Africa Time is always UTC+01:00.
const LAGOS_OFFSET = "+01:00";

/** ISO timestamp -> value for <input type="datetime-local"> in Lagos time. */
export function toLagosInput(value: string | null | undefined): string {
  if (!value) return "";
  const shifted = new Date(new Date(value).getTime() + 60 * 60 * 1000);
  return shifted.toISOString().slice(0, 16);
}

/** <input type="datetime-local"> value (Lagos time) -> ISO timestamp with offset. */
export function fromLagosInput(value: string): string | null {
  return value ? `${value}:00${LAGOS_OFFSET}` : null;
}

export const STATUS_LABELS: Record<string, string> = {
  DRAFT: "Draft",
  SCHEDULED: "Scheduled",
  OPEN: "Voting open",
  CLOSED: "Voting closed",
  RESULTS_PENDING: "Results pending",
  RESULTS_VERIFIED: "Results verified",
  PUBLISHED: "Results published",
  ARCHIVED: "Archived",
  CANCELLED: "Cancelled",
};

export const MODE_LABELS: Record<string, string> = {
  REGISTRY: "Registry (pre-registered voters)",
  OPEN: "Open (department code check only)",
};
