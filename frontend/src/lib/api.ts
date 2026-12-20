export type MeterId = "MH01" | "BR02" | "user";

export interface SourceMetadata {
  meter_id: MeterId;
  source: string;
  source_type: string;
  is_live_telemetry: false;
  location: string | null;
  feeder_type: string | null;
  coverage: Record<string, number | string> | null;
}

export interface EmptyResponse extends Partial<SourceMetadata> {
  status: "empty" | "insufficient_data";
  has_data: false;
  data_scanned?: boolean;
  reason: string;
  forecasts: [];
  anomalies: [];
  total_predicted_consumption_kwh: null;
  monthly_bills_count?: number;
}

export function isEmptyDataResponse(
  value: { has_data?: boolean; status?: string } | null | undefined,
): boolean {
  return Boolean(
    value &&
      (value.has_data === false ||
        value.status === "empty" ||
        value.status === "insufficient_data"),
  );
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const WORKSPACE_KEY = "wattwise.workspace_id";

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

export function getWorkspaceId(): string {
  const saved = localStorage.getItem(WORKSPACE_KEY);
  if (saved) return saved;
  const workspaceId = crypto.randomUUID();
  localStorage.setItem(WORKSPACE_KEY, workspaceId);
  return workspaceId;
}

export async function api<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Workspace-Id", getWorkspaceId());
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(apiUrl(path), { ...init, headers });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      typeof body?.detail === "string" ? body.detail : `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return body as T;
}

export function meterQuery(meterId: MeterId): string {
  return `meter_id=${encodeURIComponent(meterId)}`;
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}
