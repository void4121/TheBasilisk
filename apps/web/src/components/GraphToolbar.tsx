// Above the graph: layout + edge style, zoom/fit, saved views, path between two nodes, entity-type filter.
import { RefObject, useCallback, useEffect, useState } from "react";
import { api, GraphViewSaved, Node } from "../api";
import { entityStyle } from "../entityTypes";
import { Icon } from "../icons";
import { iconBtn, input } from "../ui";
import { DragMode, EDGE_STYLES, EdgeStyle, GraphHandle, LAYOUTS, LayoutName, Viewport } from "./GraphView";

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
  layout: LayoutName;
  setLayout: (l: LayoutName) => void;
  edgeStyle: EdgeStyle;
  setEdgeStyle: (e: EdgeStyle) => void;
  edgeLabels: boolean;
  setEdgeLabels: (b: boolean) => void;
  mode: DragMode;
  setMode: (m: DragMode) => void;
  onDelete: () => void;
}

const seg = (on: boolean) => `inline-flex items-center gap-1 rounded px-2 py-1 ${on ? "bg-sky-600 text-white" : "text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200"}`;

const sel = `${input} py-1 pl-1.5 pr-1 text-xs`;
const Sep = () => <div className="mx-1 h-5 w-px bg-zinc-800" />;

export default function GraphToolbar(p: Props) {
  const { caseId, selected, graph, hiddenTypes, setHiddenTypes, say } = p;
  const [views, setViews] = useState<GraphViewSaved[]>([]);
  const load = useCallback(() => { api.views(caseId).then(setViews).catch(() => undefined); }, [caseId]);
  useEffect(load, [load]);


  const save = async () => {
    const name = prompt("Save the current layout as view:", views[0]?.name ?? "default");
    if (!name || !graph.current) return;
    const v = graph.current.viewport();
    await api.saveView(caseId, { name, positions: v.positions, hidden_types: hiddenTypes, zoom: v.zoom, pan: v.pan });
    load(); say(`View "${name}" saved`);
  };
  const open = (value: string) => {
    if (value === "__delete") { void remove(); return; }
    const v = views.find((x) => String(x.id) === value);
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
    if (!r.found) { say("No path between the two selected entities"); p.setHighlight(null); return; }
    p.setHighlight({ nodes: r.nodes, edges: r.edges });
    say(`Path: ${r.nodes.length - 1} hop(s)`);
  };

  return (
    <div className="flex h-10 shrink-0 items-center gap-1.5 overflow-x-auto whitespace-nowrap px-1 py-1.5 text-xs">
      <div className="flex rounded-md border border-zinc-800 bg-zinc-900 p-0.5">
        <button className={seg(p.mode === "select")} onClick={() => p.setMode("select")} title="Select (V): drag on empty canvas draws a selection box. Middle mouse or Space+drag pans.">
          <Icon name="cursor" size={13} />Select</button>
        <button className={seg(p.mode === "pan")} onClick={() => p.setMode("pan")} title="Pan (H): drag moves the view. Shift+drag still draws a selection box.">
          <Icon name="hand" size={13} />Pan</button>
      </div>
      <button className={`${iconBtn} ${selected.length ? "text-red-300" : ""}`} onClick={p.onDelete} disabled={selected.length === 0}
        title="Delete the selected entities (Delete key)"><Icon name="trash" size={14} />{selected.length > 1 && <span className="ml-1">{selected.length}</span>}</button>
      <Sep />
      <label className="flex items-center gap-1.5 text-zinc-500" title="Layout"><Icon name="share" size={14} />
        <select className={sel} value={p.layout} onChange={(e) => p.setLayout(e.target.value as LayoutName)}>
          {LAYOUTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>
      <label className="flex items-center gap-1.5 text-zinc-500" title="Link lines"><Icon name="route" size={14} />
        <select className={sel} value={p.edgeStyle} onChange={(e) => p.setEdgeStyle(e.target.value as EdgeStyle)}>
          {EDGE_STYLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>
      <label className="flex cursor-pointer items-center gap-1 text-zinc-400"><input type="checkbox" checked={p.edgeLabels} onChange={(e) => p.setEdgeLabels(e.target.checked)} />Labels</label>
      <button className={iconBtn} onClick={() => graph.current?.relayout()} title="Re-run layout"><Icon name="play" size={13} /></button>
      <Sep />
      <button className={iconBtn} onClick={() => graph.current?.zoomBy(1 / 1.25)} title="Zoom out (-)"><Icon name="minus" size={15} /></button>
      <button className={iconBtn} onClick={() => graph.current?.zoomBy(1.25)} title="Zoom in (+)"><Icon name="plus" size={15} /></button>
      <button className={iconBtn} onClick={() => graph.current?.fit()} title="Fit to screen (0)"><Icon name="fit" size={15} /></button>
      <button className={iconBtn} onClick={() => graph.current?.zoomToSelection()} disabled={selected.length === 0} title="Zoom to selection"><Icon name="focus" size={15} /></button>
      <Sep />
      <select className={sel} value="" onChange={(e) => open(e.target.value)} title="Saved views (positions, zoom, hidden types)">
        <option value="">Views…</option>
        {views.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
        {views.length > 0 && <option value="__delete">Delete a view…</option>}
      </select>
      <button className={iconBtn} onClick={save} title="Save current view"><Icon name="save" size={15} /></button>
      <button className={iconBtn} onClick={path} disabled={selected.length !== 2} title="Find path between the two selected nodes"><Icon name="route" size={15} /></button>
      {p.highlight && <button className="rounded px-2 py-0.5 text-amber-300 hover:bg-zinc-800" onClick={() => p.setHighlight(null)}>Clear path</button>}
    </div>
  );
}

/** Floating legend in the corner of the canvas: entity types with counts; click to hide/show a type. */
export function TypeLegend({ nodes, hiddenTypes, setHiddenTypes }: { nodes: Node[]; hiddenTypes: string[]; setHiddenTypes: (t: string[]) => void }) {
  const counts = nodes.reduce<Record<string, number>>((a, n) => ({ ...a, [n.type]: (a[n.type] ?? 0) + 1 }), {});
  const types = Object.keys(counts).sort();
  if (types.length === 0) return null;
  const toggle = (t: string) => setHiddenTypes(hiddenTypes.includes(t) ? hiddenTypes.filter((x) => x !== t) : [...hiddenTypes, t]);
  return (
    <div className="absolute bottom-3 left-3 z-10 flex max-w-[calc(100%-1.5rem)] gap-0.5 overflow-x-auto rounded-lg border border-zinc-800 bg-zinc-950/85 p-1.5 text-xs backdrop-blur">
      {types.map((t) => {
        const st = entityStyle(t), hidden = hiddenTypes.includes(t);
        return (
          <button key={t} onClick={() => toggle(t)} title={hidden ? `Show ${st.label}` : `Hide ${st.label}`}
            className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-0.5 hover:bg-zinc-800 ${hidden ? "text-zinc-600 line-through" : "text-zinc-300"}`}>
            <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: hidden ? "#3f3f46" : st.color }} />{st.label}<span className="text-zinc-500">{counts[t]}</span>
          </button>
        );
      })}
    </div>
  );
}
