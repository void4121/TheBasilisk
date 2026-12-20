// Thin typed API client. TODO(openapi): replace with a client generated from /openapi.json.
export interface Case { id: number; name: string; description: string; scope: string }
export interface Node { id: number; type: string; value: string; label: string; source: string; attrs: Record<string, unknown> }
export interface Edge { id: number; source: number; target: number; type: string }
export interface TransformInfo { id: string; name: string; description: string; input_types: string[]; output_types: string[]; passive: boolean; timeout: number }
export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export interface Job {
  id: number; case_id: number; kind: string; target: string;
  params: { entity_ids?: number[]; options?: Record<string, unknown> };
  status: JobStatus; result: { entities_emitted?: number; edges_emitted?: number }; error: string;
  created_at: string; started_at: string | null; finished_at: string | null;
}
export interface JobLine { seq: number; ts: string; stream: "info" | "stdout" | "stderr" | "result"; text: string }
export const isFinal = (s: JobStatus) => s === "succeeded" || s === "failed" || s === "cancelled";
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
  const r = await fetch(`/api/v1${path}`, { headers: { "Content-Type": "application/json" }, ...init });
  if (r.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED)); // AuthGate shows the login page
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
  return r.json();
}
export const UNAUTHORIZED = "osint:unauthorized";
export interface AuthStatus { auth_disabled: boolean; setup_required: boolean; user: { username: string } | null }
const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const api = {
  authStatus: () => req<AuthStatus>("/auth/status"),
  setup: (username: string, password: string) => req<{ username: string }>("/auth/setup", post({ username, password })),
  login: (username: string, password: string) => req<{ username: string }>("/auth/login", post({ username, password })),
  logout: () => req<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  changePassword: (current_password: string, new_password: string) => req<{ ok: boolean }>("/auth/password", post({ current_password, new_password })),
  cases: () => req<Case[]>("/cases"),
  createCase: (c: Omit<Case, "id">) => req<Case>("/cases", post(c)),
  updateCase: (id: number, c: Omit<Case, "id">) => req<Case>(`/cases/${id}`, { method: "PUT", body: JSON.stringify(c) }),
  graph: (id: number) => req<{ nodes: Node[]; edges: Edge[] }>(`/cases/${id}/graph`),
  addEntity: (id: number, type: string, value: string) => req<Node>(`/cases/${id}/entities`, post({ type, value })),
  deleteEntity: (id: number, eid: number) => req(`/cases/${id}/entities/${eid}`, { method: "DELETE" }),
  plugins: () => req<PluginInfo[]>("/plugins"),
  pluginSettings: (id: string) => req<PluginSetting[]>(`/plugins/${id}/settings`),
  savePluginSettings: (id: string, values: Record<string, SettingValue>) =>
    req<PluginSetting[]>(`/plugins/${id}/settings`, { method: "PUT", body: JSON.stringify({ values }) }),
  run: (id: number, transform: string, entity_ids: number[]) =>
    req<{ entities_emitted: number; edges_emitted: number }>(`/cases/${id}/transforms/run`, post({ transform, entity_ids })),
  startJob: (id: number, transform: string, entity_ids: number[], options: Record<string, unknown> = {}) =>
    req<Job>(`/cases/${id}/jobs`, post({ transform, entity_ids, options })),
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

export const ENTITY_TYPES = ["domain", "host", "ip", "email", "person", "company", "username", "url", "netblock"];
