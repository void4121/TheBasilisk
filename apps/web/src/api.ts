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
export type TransformInfo = S["TransformOut"];
export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export type Job = Omit<S["JobOut"], "status" | "result" | "params"> & {
  status: JobStatus; // the schema only says "string"
  params: { entity_ids?: number[]; options?: Record<string, unknown>; graph_id?: number | null; auto?: { rule: number; depth: number } };
  result: { entities_emitted?: number; edges_emitted?: number };
};
export interface JobLine { seq: number; ts: string; stream: "info" | "stdout" | "stderr" | "result"; text: string }
export const isFinal = (s: JobStatus) => s === "succeeded" || s === "failed" || s === "cancelled";
export type Note = S["NoteOut"];
export type EvidenceItem = S["EvidenceOut"];
export type TimelineEvent = S["TimelineEventOut"];
export type PluginTabInfo = S["PluginTabOut"];
export type PluginInfo = S["PluginOut"];
export type SettingValue = string | number | boolean | null;
export type PluginSetting = S["PluginSettingOut"];
export type AutoRule = S["AutoRuleOut"];
export type Intake = S["Intake"];
export type Confidence = S["EdgeOut"]["confidence"];
export type Activity = S["ActivityOut"];
export type Dossier = S["DossierOut"];
export type DossierItem = S["DossierItem"];
export type AttackSurface = S["AttackSurfaceOut"];
export type AttackSurfaceAsset = S["AttackSurfaceAsset"];
export type AssetVuln = S["AssetVuln"];
export type ExifResult = S["ExifOut"];
export type ChronoEvent = S["ChronoEvent"];
export type Exploit = S["ExploitOut"];
export type ExploitIn = S["ExploitIn"];
export type ExploitStatus = S["ExploitOut"]["status"];
export type ExploitCandidate = { title: string; source?: string; ref?: string; url?: string; path?: string; type?: string; platform?: string };

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api/v1${path}`, { ...init, headers: { "Content-Type": "application/json", ...init?.headers } });
  if (r.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED)); // AuthGate shows the login page
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
  return r.json();
}
export const UNAUTHORIZED = "osint:unauthorized";
export type ToolMethod = S["ToolMethodOut"];
export type ToolInfo = S["ToolOut"];
export type ToolInstall = S["ToolInstallOut"];
export type AuthStatus = S["AuthStatusOut"];
const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const api = {
  authStatus: () => req<AuthStatus>("/auth/status"),
  setup: (username: string, password: string) => req<{ username: string }>("/auth/setup", post({ username, password })),
  login: (username: string, password: string) => req<{ username: string }>("/auth/login", post({ username, password })),
  logout: () => req<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  changePassword: (current_password: string, new_password: string) => req<{ ok: boolean }>("/auth/password", post({ current_password, new_password })),
  tools: () => req<S["ToolsOut"]>("/tools"),
  installTool: (plugin_id: string, bin: string, method: string) => req<ToolInstall>("/tools/install", post({ plugin_id, bin, method })),
  toolInstall: (id: number) => req<ToolInstall>(`/tools/installs/${id}`),
  cases: () => req<Case[]>("/cases"),
  createCase: (c: Omit<Case, "id">) => req<Case>("/cases", post(c)),
  updateCase: (id: number, c: Omit<Case, "id">) => req<Case>(`/cases/${id}`, { method: "PUT", body: JSON.stringify(c) }),
  graph: (id: number) => req<{ nodes: Node[]; edges: Edge[] }>(`/cases/${id}/graph`),
  addEntity: (id: number, type: string, value: string, graph_id: number | null = null) => req<Node>(`/cases/${id}/entities`, post({ type, value, graph_id })),
  editEntity: (id: number, eid: number, patch: { value?: string; label?: string; merge?: boolean; subject?: boolean; criticality?: Node["criticality"] }) =>
    req<Node>(`/cases/${id}/entities/${eid}`, { method: "PATCH", body: JSON.stringify(patch) }),
  addEdge: (id: number, source: number, target: number, type: string, confidence: Confidence = "", note = "") =>
    req<Edge>(`/cases/${id}/edges`, post({ source, target, type, confidence, note })),
  rateEdge: (id: number, edgeId: number, patch: { confidence?: Confidence; note?: string }) =>
    req<Edge>(`/cases/${id}/edges/${edgeId}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteEdge: (id: number, edgeId: number) => req<{ deleted: number }>(`/cases/${id}/edges/${edgeId}`, { method: "DELETE" }),
  subjects: (id: number) => req<Node[]>(`/cases/${id}/subjects`),
  dossier: (id: number, eid: number, depth = 2, includeRuledOut = false) =>
    req<Dossier>(`/cases/${id}/subjects/${eid}/dossier?depth=${depth}&include_ruled_out=${includeRuledOut}`),
  subjectTimeline: (id: number, eid: number) => req<ChronoEvent[]>(`/cases/${id}/subjects/${eid}/timeline`),
  evidenceMetadata: (id: number, evId: number, createLocation = false) =>
    req<ExifResult>(`/cases/${id}/evidence/${evId}/metadata`, post({ create_location: createLocation })),
  activity: (id: number) => req<Activity[]>(`/cases/${id}/activity`),
  attackSurface: (id: number) => req<AttackSurface>(`/cases/${id}/attack-surface`),
  exploits: (id: number) => req<Exploit[]>(`/cases/${id}/exploits`),
  createExploit: (id: number, body: ExploitIn) => req<Exploit>(`/cases/${id}/exploits`, post(body)),
  updateExploit: (id: number, xid: number, patch: Partial<ExploitIn> & { clear_entity?: boolean }) =>
    req<Exploit>(`/cases/${id}/exploits/${xid}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteExploit: (id: number, xid: number) => req<{ deleted: number }>(`/cases/${id}/exploits/${xid}`, { method: "DELETE" }),
  pluginAction: <T>(pluginId: string, actionId: string, caseId: number | null, params: Record<string, unknown>) =>
    req<T>(`/plugins/${pluginId}/actions/${actionId}`, post({ case_id: caseId, params })),
  capture: (id: number, url: string, entity_id: number | null, note = "") => req<EvidenceItem[]>(`/cases/${id}/captures`, post({ url, entity_id, note })),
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
  stageRestore: (file: File) => req<{ staged: boolean; bytes: number; message: string }>("/system/restore",
    { method: "PUT", body: file, headers: { "Content-Type": "application/octet-stream" } }),
  cancelRestore: () => req<{ staged: boolean }>("/system/restore", { method: "DELETE" }),
  automations: (id: number) => req<AutoRule[]>(`/cases/${id}/automations`),
  addAutomation: (id: number, entity_type: string, transform: string) => req<AutoRule>(`/cases/${id}/automations`, post({ entity_type, transform })),
  setAutomation: (id: number, rid: number, enabled: boolean) => req<AutoRule>(`/cases/${id}/automations/${rid}`, { method: "PATCH", body: JSON.stringify({ enabled }) }),
  deleteAutomation: (id: number, rid: number) => req<{ deleted: number }>(`/cases/${id}/automations/${rid}`, { method: "DELETE" }),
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
  reportUrl: (id: number, format: "html" | "md", confirmedOnly = false) => `/api/v1/cases/${id}/report?format=${format}${confirmedOnly ? "&confirmed_only=true" : ""}`,
  plugins: () => req<PluginInfo[]>("/plugins"),
  pluginSettings: (id: string) => req<PluginSetting[]>(`/plugins/${id}/settings`),
  savePluginSettings: (id: string, values: Record<string, SettingValue>) =>
    req<PluginSetting[]>(`/plugins/${id}/settings`, { method: "PUT", body: JSON.stringify({ values }) }),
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
