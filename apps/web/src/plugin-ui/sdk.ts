// @osint/plugin-ui - the ONLY module plugin frontends may import (mirror of the backend's app.sdk).
// It is a contract: changing or removing an export needs an ADR (golden rule 7).
import type { ComponentType } from "react";
import { api, Case, Node } from "../api";

export { useCallback, useEffect, useMemo, useRef, useState } from "react";
export type { ReactNode } from "react";
export type { Case, Job, JobLine, Node } from "../api";
export { isFinal } from "../api";
export { default as JobLog } from "../components/JobLog";
export * as ui from "../ui";

/** Props every plugin tab component receives. */
export interface TabProps {
  pluginId: string;
  caseId: number | null;      // null on global tabs when no case is selected
  currentCase: Case | null;
  selected: Node[];           // nodes selected in the graph
  refreshGraph: () => void;   // reload the graph after you changed entities
}

export interface PluginFrontend { tabs: Record<string, ComponentType<TabProps>> }

/** Wrap your plugin's default export: `export default definePlugin({ tabs: { MyTab } })`. */
export const definePlugin = (p: PluginFrontend): PluginFrontend => p;

/** Call one of your plugin's backend @action functions. Throws Error(detail) on failure. */
export async function callAction<T = unknown>(pluginId: string, actionId: string, params: Record<string, unknown> = {},
                                              caseId: number | null = null): Promise<T> {
  const r = await fetch(`/api/v1/plugins/${pluginId}/actions/${actionId}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ case_id: caseId, params }),
  });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
  return r.json() as Promise<T>;
}

/** Host operations a tab may use. Transforms started here are scope-checked like any other. */
export const host = {
  addEntity: api.addEntity,
  graph: api.graph,
  startJob: (caseId: number, transform: string, entityIds: number[], options: Record<string, unknown> = {}) =>
    api.startJob(caseId, transform, entityIds, options),
  jobs: api.jobs,
  cancelJob: api.cancelJob,
};
