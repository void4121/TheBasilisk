// Thin typed API client. TODO(openapi): replace with a client generated from /openapi.json.
export interface Case { id: number; name: string; description: string; scope: string }
export interface Node { id: number; type: string; value: string; label: string; source: string }
export interface Edge { id: number; source: number; target: number; type: string }
export interface TransformInfo { id: string; name: string; description: string; input_types: string[]; output_types: string[]; passive: boolean }
export interface PluginInfo { id: string; name: string; version: string; description: string; error: string | null; transforms: TransformInfo[] }

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api/v1${path}`, { headers: { "Content-Type": "application/json" }, ...init });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
  return r.json();
}
const post = (body: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(body) });

export const api = {
  cases: () => req<Case[]>("/cases"),
  createCase: (c: Omit<Case, "id">) => req<Case>("/cases", post(c)),
  updateCase: (id: number, c: Omit<Case, "id">) => req<Case>(`/cases/${id}`, { method: "PUT", body: JSON.stringify(c) }),
  graph: (id: number) => req<{ nodes: Node[]; edges: Edge[] }>(`/cases/${id}/graph`),
  addEntity: (id: number, type: string, value: string) => req<Node>(`/cases/${id}/entities`, post({ type, value })),
  deleteEntity: (id: number, eid: number) => req(`/cases/${id}/entities/${eid}`, { method: "DELETE" }),
  plugins: () => req<PluginInfo[]>("/plugins"),
  run: (id: number, transform: string, entity_ids: number[]) =>
    req<{ entities_emitted: number; edges_emitted: number }>(`/cases/${id}/transforms/run`, post({ transform, entity_ids })),
};

export const ENTITY_TYPES = ["domain", "host", "ip", "email", "person", "company", "username", "url", "netblock"];
