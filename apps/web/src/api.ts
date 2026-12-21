// Thin API client. Response types come from the backend's OpenAPI schema (src/generated/openapi.ts,
// regenerate with `make api-types` after changing a route or schema; a backend test fails if you forget).
import type { components } from "./generated/openapi";

type S = components["schemas"];
export type Case = S["CaseOut"];
export type Node = S["NodeOut"];
export type Edge = S["EdgeOut"];
export type GraphViewSaved = S["ViewOut"];
export type GraphViewIn = S["ViewIn"];
export type PathResult = S["PathOut"];
export type CaseGraph = S["CaseGraphOut"];
export type DataInfo = Omit<S["DataInfoOut"], "usage"> & { usage: { name: string; bytes: number }[] };
export interface TransformInfo { id: string; name: string; description: string; input_types: string[]; output_types: string[]; passive: boolean; timeout: number; needs_options: boolean }
export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export type Job = Omit<S["JobOut"], "status" | "result" | "params"> & {
  status: JobStatus; // the schema only says "string"
  params: { entity_ids?: number[]; options?: Record<string, unknown> };
  result: { entities_emitted?: number; edges_emitted?: number };
};
export interface JobLine { seq: number; ts: string; stream: "info" | "stdout" | "stderr" | "result"; text: string }
export const isFinal = (s: JobStatus) => s === "succeeded" || s === "failed" || s === "cancelled";
export interface Note { id: number; entity_id: number | null; body: string; created_at: string; updated_at: string }
export interface EvidenceItem { id: number; entity_id: number | null; filename: string; description: string; size: number; sha256: string; created_at: string }
export interface TimelineEvent { ts: string; kind: "entity" | "job" | "note" | "evidence"; text: string; source?: string; job_id?: number }
export interface PluginTabInfo { id: string; title: string; component: string; placement: "case" | "global" }
export interface PluginInfo {
  id: string; name: string; version: string; description: string; error: string | null;
  transforms: TransformInfo[]; tabs: PluginTabInfo[]; actions: { id: string; description: string }[]; has_settings: boolean;
}
export type SettingValue = string | number | boolean | null;
export interface PluginSetting {
  key: string; label: string; type: "string" | "secret" | "bool" | "int" | "choice"; help: string;
  default: SettingValue; choices?: string[]; value: SettingValue; is_set: boolean | null;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api/v1${path}`, { ...init, headers: { "Content-Type": "application/json", ...init?.headers } });
  if (r.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED)); // AuthGate shows the login page
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
  return r.json();
}
export const UNAUTHORIZED = "osint:unauthorized";
export interface ToolMethod { method: "apt" | "pipx"; package: string; command: string }
export interface ToolInfo { plugin_id: string; plugin: string; bin: string; purpose: string; path: string | null; version: string; methods: ToolMethod[] }
export interface ToolInstall { id: number; bin: string; method: string; package: string; status: "running" | "done" | "failed"; returncode: number | null; log: string[]; command: string }
export interface AuthStatus { auth_disabled: boolean; setup_required: boolean; user: { username: string } | null }
const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const api = {
  authStatus: () => req<AuthStatus>("/auth/status"),
  setup: (username: string, password: string) => req<{ username: string }>("/auth/setup", post({ username, password })),
  login: (username: string, password: string) => req<{ username: string }>("/auth/login", post({ username, password })),
  logout: () => req<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  changePassword: (current_password: string, new_password: string) => req<{ ok: boolean }>("/auth/password", post({ current_password, new_password })),
  tools: () => req<{ running: ToolInstall | null; tools: ToolInfo[] }>("/tools"),
  installTool: (plugin_id: string, bin: string, method: string) => req<ToolInstall>("/tools/install", post({ plugin_id, bin, method })),
  toolInstall: (id: number) => req<ToolInstall>(`/tools/installs/${id}`),
  cases: () => req<Case[]>("/cases"),
  createCase: (c: Omit<Case, "id">) => req<Case>("/cases", post(c)),
  updateCase: (id: number, c: Omit<Case, "id">) => req<Case>(`/cases/${id}`, { method: "PUT", body: JSON.stringify(c) }),
  graph: (id: number) => req<{ nodes: Node[]; edges: Edge[] }>(`/cases/${id}/graph`),
  addEntity: (id: number, type: string, value: string, graph_id: number | null = null) => req<Node>(`/cases/${id}/entities`, post({ type, value, graph_id })),
  editEntity: (id: number, eid: number, patch: { value?: string; label?: string }) =>
    req<Node>(`/cases/${id}/entities/${eid}`, { method: "PATCH", body: JSON.stringify(patch) }),
  graphs: (id: number) => req<CaseGraph[]>(`/cases/${id}/graphs`),
  createGraph: (id: number, name: string) => req<CaseGraph>(`/cases/${id}/graphs`, post({ name })),
  renameGraph: (id: number, gid: number, name: string) => req<CaseGraph>(`/cases/${id}/graphs/${gid}`, { method: "PATCH", body: JSON.stringify({ name }) }),
  deleteGraph: (id: number, gid: number) => req<{ deleted: number }>(`/cases/${id}/graphs/${gid}`, { method: "DELETE" }),
  breakOut: (id: number, gid: number, entity_ids: number[], name: string, move: boolean) =>
    req<S["BreakOutOut"]>(`/cases/${id}/graphs/${gid}/breakout`, post({ entity_ids, name, move })),
  removeFromGraph: (id: number, gid: number, ids: number[]) => req<{ removed: number[] }>(`/cases/${id}/graphs/${gid}/remove`, post({ ids })),
  dataInfo: () => req<DataInfo>("/system/data"),
  writeCaseFiles: () => req<{ written: number; folder: string }>("/system/case-files", { method: "POST" }),
  backupUrl: "/api/v1/system/backup",
  deleteEntity: (id: number, eid: number) => req(`/cases/${id}/entities/${eid}`, { method: "DELETE" }),
  deleteEntities: (id: number, ids: number[]) => req<{ deleted: number[] }>(`/cases/${id}/entities/delete`, post({ ids })),
  notes: (id: number, entityId?: number) => req<Note[]>(`/cases/${id}/notes${entityId ? `?entity_id=${entityId}` : ""}`),
  addNote: (id: number, body: string, entity_id: number | null) => req<Note>(`/cases/${id}/notes`, post({ body, entity_id })),
  deleteNote: (id: number, noteId: number) => req(`/cases/${id}/notes/${noteId}`, { method: "DELETE" }),
  evidence: (id: number, entityId?: number) => req<EvidenceItem[]>(`/cases/${id}/evidence${entityId ? `?entity_id=${entityId}` : ""}`),
  uploadEvidence: (id: number, file: File, entity_id: number | null, description = "") => {
    const q = new URLSearchParams({ filename: file.name, description, ...(entity_id ? { entity_id: String(entity_id) } : {}) });
    return req<EvidenceItem>(`/cases/${id}/evidence?${q}`, { method: "PUT", body: file, headers: { "Content-Type": "application/octet-stream" } });
  },
  deleteEvidence: (id: number, evId: number) => req(`/cases/${id}/evidence/${evId}`, { method: "DELETE" }),
  evidenceUrl: (id: number, evId: number) => `/api/v1/cases/${id}/evidence/${evId}/download`,
  views: (id: number) => req<GraphViewSaved[]>(`/cases/${id}/views`),
  saveView: (id: number, v: GraphViewIn) => req<GraphViewSaved>(`/cases/${id}/views`, { method: "PUT", body: JSON.stringify(v) }),
  deleteView: (id: number, viewId: number) => req(`/cases/${id}/views/${viewId}`, { method: "DELETE" }),
  path: (id: number, source: number, target: number) => req<PathResult>(`/cases/${id}/path?source=${source}&target=${target}`),
  timeline: (id: number) => req<TimelineEvent[]>(`/cases/${id}/timeline`),
  reportUrl: (id: number, format: "html" | "md") => `/api/v1/cases/${id}/report?format=${format}`,
  plugins: () => req<PluginInfo[]>("/plugins"),
  pluginSettings: (id: string) => req<PluginSetting[]>(`/plugins/${id}/settings`),
  savePluginSettings: (id: string, values: Record<string, SettingValue>) =>
    req<PluginSetting[]>(`/plugins/${id}/settings`, { method: "PUT", body: JSON.stringify({ values }) }),
  run: (id: number, transform: string, entity_ids: number[]) =>
    req<{ entities_emitted: number; edges_emitted: number }>(`/cases/${id}/transforms/run`, post({ transform, entity_ids })),
  startJob: (id: number, transform: string, entity_ids: number[], options: Record<string, unknown> = {}, graph_id: number | null = null) =>
    req<Job>(`/cases/${id}/jobs`, post({ transform, entity_ids, options, graph_id })),
  jobs: (id: number) => req<Job[]>(`/cases/${id}/jobs`),
  cancelJob: (jobId: number) => req<Job>(`/jobs/${jobId}/cancel`, { method: "POST" }),
};

/** Follow a job's output over SSE (replays history first). Returns a function that stops listening. */
export function streamJob(jobId: number, onLine: (l: JobLine) => void, onDone: (j: Job) => void): () => void {
  const es = new EventSource(`/api/v1/jobs/${jobId}/stream`);
  es.addEventListener("log", (e) => onLine(JSON.parse((e as MessageEvent<string>).data) as JobLine));
  es.addEventListener("status", (e) => { es.close(); onDone(JSON.parse((e as MessageEvent<string>).data) as Job); });
  return () => es.close();
}

export { ENTITY_TYPES } from "./entityTypes";
