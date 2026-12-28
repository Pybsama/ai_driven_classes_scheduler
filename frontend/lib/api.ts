// The only place that talks to the backend.
import { DEMO_MODE, supabase } from "@/lib/supabaseClient";
import type {
  Change, ImportReport, Mode, Overview, Preset, Proposal, RecordKind, Roster, Rule, Run, RunSummary,
  TimeSlot, Weights,
} from "@/lib/types";

const BACKEND_URL = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";

async function authHeaders(): Promise<Record<string, string>> {
  if (DEMO_MODE) return {};
  const { data } = await supabase.auth.getSession(); // refreshes an expired token
  return data.session ? { Authorization: `Bearer ${data.session.access_token}` } : {};
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${BACKEND_URL}${path}`, {
      ...init,
      headers: { ...(await authHeaders()), ...(init.headers as Record<string, string>) },
    });
  } catch {
    throw new Error(`Cannot reach the server at ${BACKEND_URL}.`);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    const message = Array.isArray(detail)
      ? detail.map((d: { msg: string }) => d.msg).join("; ")
      : detail || `Request failed (${response.status}).`;
    throw new Error(message);
  }
  return response;
}

async function json<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await send(path, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return (response.status === 204 ? undefined : await response.json()) as T;
}

async function download(path: string, fallbackName: string): Promise<void> {
  const response = await send(path);
  const header = response.headers.get("Content-Disposition") ?? "";
  const name = /filename="([^"]+)"/.exec(header)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

function upload(path: string, files: File[], replace: boolean): Promise<ImportReport> {
  const form = new FormData();
  files.forEach((file) => form.append("files", file));
  form.append("replace", String(replace));
  return send(path, { method: "POST", body: form }).then((r) => r.json());
}

export const api = {
  overview: () => json<Overview>("/overview"),
  updateSchool: (changes: { name?: string }) => json("/school", "PATCH", changes),

  roster: () => json<Roster>("/roster"),
  createRecord: (kind: RecordKind, data: unknown) => json(`/roster/${kind}`, "POST", data),
  updateRecord: (kind: RecordKind, id: string, data: unknown) => json(`/roster/${kind}/${id}`, "PATCH", data),
  deleteRecord: (kind: RecordKind, id: string) => json<void>(`/roster/${kind}/${id}`, "DELETE"),

  previewImport: (files: File[], replace: boolean) => upload("/import/preview", files, replace),
  commitImport: (files: File[], replace: boolean) => upload("/import/commit", files, replace),
  downloadTemplate: () => download("/import/template", "roster-template.xlsx"),
  downloadSample: () => download("/import/sample?classes=12", "sample-lycee.xlsx"),
  downloadRoster: () => download("/import/current", "school-roster.xlsx"),

  slots: (mode: Mode) => json<{ custom: boolean; slots: TimeSlot[] }>(`/slots/${mode}`),
  saveSlots: (mode: Mode, slots: Omit<TimeSlot, "slot_index">[]) =>
    json<{ custom: boolean; slots: TimeSlot[] }>(`/slots/${mode}`, "PUT", slots),
  resetSlots: (mode: Mode) => json<{ custom: boolean; slots: TimeSlot[] }>(`/slots/${mode}`, "DELETE"),

  rules: () => json<Rule[]>("/constraints"),
  createRule: (rule: unknown) => json("/constraints", "POST", rule),
  updateRule: (id: string, changes: unknown) => json(`/constraints/${id}`, "PATCH", changes),
  deleteRule: (id: string) => json<void>(`/constraints/${id}`, "DELETE"),
  presets: () => json<Preset[]>("/presets"),
  applyPreset: (key: string) => json(`/presets/${key}`, "POST"),
  weights: (mode: Mode) => json<{ weights: Weights; defaults: Weights }>(`/weights/${mode}`),
  saveWeights: (mode: Mode, weights: Weights) => json<Weights>(`/weights/${mode}`, "PUT", weights),

  propose: (message: string, mode: Mode) => json<Proposal>("/copilot/propose", "POST", { message, mode }),
  proposals: () => json<Proposal[]>("/copilot/proposals"),
  decide: (id: string, decision: "approve" | "reject") =>
    json<Proposal>(`/copilot/proposals/${id}/${decision}`, "POST"),

  runs: () => json<RunSummary[]>("/runs"),
  run: (id: string) => json<Run>(`/runs/${id}`),
  createRun: (body: { mode: Mode; time_limit_seconds: number; base_run_id?: string }) =>
    json<Run>("/runs", "POST", body),
  deleteRun: (id: string) => json<void>(`/runs/${id}`, "DELETE"),
  diff: (id: string, against: string) => json<{ changes: Change[] }>(`/runs/${id}/diff?against=${against}`),
  pin: (
    runId: string,
    body: {
      requirement_id: string; day: number; slot_index: number;
      target_day?: number; target_slot_index?: number;
    },
  ) => json(`/runs/${runId}/pins`, "POST", body),
  exportRun: (id: string, format: "xlsx" | "pdf", view: string, entity?: string) =>
    download(
      `/runs/${id}/export?format=${format}&view=${view}${entity ? `&entity=${encodeURIComponent(entity)}` : ""}`,
      `timetable.${format}`,
    ),
};
