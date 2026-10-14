// All timestamps are stored in UTC and shown in West Africa Time.
const TIME_ZONE = "Africa/Lagos";

const dateTime = new Intl.DateTimeFormat("en-NG", {
  timeZone: TIME_ZONE,
  dateStyle: "medium",
  timeStyle: "short",
});

export function formatDateTime(value: string | null | undefined): string {
  return value ? dateTime.format(new Date(value)) : "—";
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
