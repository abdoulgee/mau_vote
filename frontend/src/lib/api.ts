import type { components } from "./api-schema";

type Schemas = components["schemas"];
export type Me = Schemas["MeResponse"];
export type Role = Me["role"];
export type SessionOut = Schemas["SessionOut"];
export type DepartmentOut = Schemas["DepartmentOut"];
export type DepartmentCreate = Schemas["DepartmentCreate"];
export type DepartmentCreatedOut = Schemas["DepartmentCreatedOut"];
export type DepartmentUpdate = Schemas["DepartmentUpdate"];
export type SetupLinkOut = Schemas["SetupLinkOut"];
export type AuditLogOut = Schemas["AuditLogOut"];
export type ChainVerificationOut = Schemas["ChainVerificationOut"];
export type AdminDashboardOut = Schemas["AdminDashboardOut"];
export type ElcomDashboardOut = Schemas["ElcomDashboardOut"];
export type ElcomDepartmentOut = Schemas["ElcomDepartmentOut"];
export type ElectionStatus = Schemas["ElectionSummary"]["status"];
export type VotingMode = NonNullable<Schemas["ElectionSummary"]["voting_mode"]>;
export type ElectionSummary = Schemas["ElectionSummary"];
export type ElectionDetail = Schemas["ElectionDetail"];
export type ElectionUpdate = Schemas["ElectionUpdate"];
export type PositionOut = Schemas["PositionOut"];
export type CandidateOut = Schemas["CandidateOut"];
export type CandidateSearchOut = Schemas["CandidateSearchOut"];
export type ReadinessOut = Schemas["ReadinessOut"];
export type PublicElectionSummary = Schemas["PublicElectionSummary"];
export type PublicElectionDetail = Schemas["PublicElectionDetail"];
export type FormOut = Schemas["FormOut"];
export type FormUpdate = Schemas["FormUpdate"];
export type FieldOut = Schemas["FieldOut"];
export type FieldIn = Schemas["FieldIn"];
export type FieldType = FieldOut["field_type"];
export type PublicFormOut = Schemas["PublicFormOut"];
export type RegistrationOut = Schemas["RegistrationOut"];
export type StatusLookupOut = Schemas["StatusLookupOut"];
export type VoterOut = Schemas["VoterOut"];
export type RegistrySummary = Schemas["RegistrySummary"];
export type BulkReviewOut = Schemas["BulkReviewOut"];
export type VotingInfoOut = Schemas["VotingInfoOut"];
export type BallotOut = Schemas["BallotOut"];
export type BallotPositionOut = Schemas["BallotPositionOut"];
export type TurnoutOut = Schemas["TurnoutOut"];
export type ResultOut = Schemas["ResultOut"];
export type HistoryItem = Schemas["HistoryItem"];
export type SettingsOut = Schemas["SettingsOut"];
export type SettingsUpdate = Schemas["SettingsUpdate"];
export type OversightRow = Schemas["OversightRow"];
export type ParticipationRow = Schemas["ParticipationRow"];
export type RegistryStatsOut = Schemas["RegistryStatsOut"];
export type UniversityOut = Schemas["UniversityOut"];
export type UniversityUpdate = Schemas["UniversityUpdate"];
export type PersonOut = Schemas["PersonOut"];
export type PersonGroup = PersonOut["group"];
export type Page<T> = { items: T[]; total: number; page: number; page_size: number };

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

function readCookie(name: string): string | undefined {
  return document.cookie
    .split("; ")
    .find((part) => part.startsWith(`${name}=`))
    ?.slice(name.length + 1);
}

type Method = "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
type Query = Record<string, string | number | boolean | undefined | null>;

export async function api<T>(
  path: string,
  options: { method?: Method; body?: unknown; query?: Query; form?: FormData; ifMatch?: number } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  // Multipart bodies set their own Content-Type (with the boundary).
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.ifMatch !== undefined) headers["If-Match"] = String(options.ifMatch);
  if (method !== "GET") {
    // Double-submit CSRF token: the backend compares it with the session.
    const csrf = readCookie("mv_csrf");
    if (csrf) headers["X-CSRF-Token"] = csrf;
  }

  let url = `/api/v1${path}`;
  if (options.query) {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(options.query)) {
      if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
    }
    if (params.size) url += `?${params}`;
  }

  const response = await fetch(url, {
    method,
    headers,
    body: options.form ?? (options.body === undefined ? undefined : JSON.stringify(options.body)),
    credentials: "same-origin",
    cache: "no-store",
  });

  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = data?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "HTTP_ERROR",
      error?.message ?? "Something went wrong. Please try again.",
      error?.details ?? {},
    );
  }
  return data as T;
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  return "Could not reach the server. Check your connection and try again.";
}
