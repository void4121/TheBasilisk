// Above the graph: saved views, entity-type filter, path between two selected nodes, fit/re-layout.
import { RefObject, useCallback, useEffect, useState } from "react";
import { api, GraphViewSaved, Node } from "../api";
import { btn, input } from "../ui";
import { COLORS, GraphHandle, Viewport } from "./GraphView";

interface Props {
  caseId: number;
  nodes: Node[];
  selected: number[];
  graph: RefObject<GraphHandle | null>;
  hiddenTypes: string[];
  setHiddenTypes: (t: string[]) => void;
  highlight: boolean;
  setHighlight: (h: { nodes: number[]; edges: number[] } | null) => void;
  say: (msg: string) => void;
}

export default function GraphToolbar({ caseId, nodes, selected, graph, hiddenTypes, setHiddenTypes, highlight, setHighlight, say }: Props) {
  const [views, setViews] = useState<GraphViewSaved[]>([]);
  const load = useCallback(() => { api.views(caseId).then(setViews).catch(() => undefined); }, [caseId]);
  useEffect(load, [load]);

  const types = [...new Set(nodes.map((n) => n.type))].sort();
  const toggleType = (t: string) => setHiddenTypes(hiddenTypes.includes(t) ? hiddenTypes.filter((x) => x !== t) : [...hiddenTypes, t]);

  const save = async () => {
    const name = prompt("Save the current layout as view:", views[0]?.name ?? "default");
    if (!name || !graph.current) return;
    const v = graph.current.viewport();
    await api.saveView(caseId, { name, positions: v.positions, hidden_types: hiddenTypes, zoom: v.zoom, pan: v.pan });
    load(); say(`View "${name}" saved`);
  };
  const open = (id: string) => {
    const v = views.find((x) => String(x.id) === id);
    if (!v || !graph.current) return;
    setHiddenTypes(v.hidden_types ?? []);
    graph.current.restore({ positions: (v.positions ?? {}) as Viewport["positions"], zoom: v.zoom ?? undefined, pan: v.pan ? { x: v.pan.x, y: v.pan.y } : undefined });
  };
  const remove = async () => {
    const name = prompt(`Delete which view? (${views.map((v) => v.name).join(", ")})`);
    const v = views.find((x) => x.name === name);
    if (v) { await api.deleteView(caseId, v.id); load(); }
  };
  const path = async () => {
    const [a, b] = selected;
    const r = await api.path(caseId, a, b);
    if (!r.found) { say("No path between the two selected entities"); setHighlight(null); return; }
    setHighlight({ nodes: r.nodes, edges: r.edges });
    say(`Path: ${r.nodes.length - 1} hop(s)`);
  };

  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-zinc-800 px-3 py-1.5 text-xs">
      <select className={input} value="" onChange={(e) => open(e.target.value)}>
        <option value="">Views…</option>{views.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
      </select>
      <button className={btn} onClick={save}>Save view</button>
      {views.length > 0 && <button className={btn} onClick={remove}>Delete view</button>}
      <button className={btn} onClick={() => graph.current?.fit()}>Fit</button>
      <button className={btn} onClick={() => graph.current?.relayout()}>Re-layout</button>
      <button className={btn} onClick={path} disabled={selected.length !== 2} title="Select exactly two nodes">Find path</button>
      {highlight && <button className={btn} onClick={() => setHighlight(null)}>Clear path</button>}
      <span className="ml-2 text-zinc-500">Show:</span>
      {types.map((t) => (
        <button key={t} onClick={() => toggleType(t)} className={`rounded-full px-2 py-0.5 ${hiddenTypes.includes(t) ? "bg-zinc-800 text-zinc-600 line-through" : "text-zinc-950"}`}
          style={hiddenTypes.includes(t) ? undefined : { backgroundColor: COLORS[t] ?? "#a1a1aa" }}>{t}</button>
      ))}
    </div>
  );
}
