// The investigation workspace: entity palette | toolbar + graph | inspector, with the jobs dock below.
// Every panel can be resized (drag the dividers) or collapsed; sizes are remembered per browser.
import { DragEvent, MutableRefObject, useLayoutEffect, useState } from "react";
import { api, CaseGraph, Edge, Job, Node } from "../api";
import { entityStyle } from "../entityTypes";
import { Icon } from "../icons";
import { iconBtn, input } from "../ui";
import BreakOutDialog from "./BreakOutDialog";
import EntityPalette, { DRAG_MIME } from "./EntityPalette";
import GraphTabs from "./GraphTabs";
import GraphToolbar, { TypeLegend } from "./GraphToolbar";
import GraphView, { DragMode, EdgeStyle, GraphHandle, LayoutName } from "./GraphView";
import Inspector, { RunnableTransform } from "./Inspector";
import JobsPanel from "./JobsPanel";
import { MenuItem, MenuLabel, MenuSep, menuBox, useOutside } from "./Menu";
import Splitter, { useStored } from "./Splitter";

interface Props {
  caseId: number;
  /** What the active graph shows (App filters the case down to it). */
  graph: { nodes: Node[]; edges: Edge[] };
  graphs: CaseGraph[];
  activeGraph: CaseGraph | null;
  setActiveGraph: (id: number) => void;
  reload: () => void;
  selected: number[];
  setSelected: (ids: number[]) => void;
  graphRef: MutableRefObject<GraphHandle | null>;
  transforms: RunnableTransform[];
  onRun: (transformId: string) => void;
  onDelete: () => void;
  say: (msg: string) => void;
  focusJob: number | null;
  setFocusJob: (id: number) => void;
  onJobFinished: (j: Job) => void;
  jobsOpen: boolean;
  setJobsOpen: (o: boolean) => void;
  onRunning: (n: number) => void;
  onOpenDossier: (id: number) => void;
}

interface Pending { type: string; x: number; y: number; model: { x: number; y: number } }

export default function GraphPage(p: Props) {
  const { caseId, graph, graphRef, selected, say } = p;
  const [paletteW, setPaletteW] = useStored("paletteW", 240);
  const [paletteOpen, setPaletteOpen] = useStored("paletteOpen", true);
  const [inspW, setInspW] = useStored("inspectorW", 360);
  const [inspOpen, setInspOpen] = useStored("inspectorOpen", true);
  const [jobsH, setJobsH] = useStored("jobsH", 200);
  const [layout, setLayout] = useStored<LayoutName>("layout", "tree-lr");
  const [edgeStyle, setEdgeStyle] = useStored<EdgeStyle>("edgeStyle", "auto");
  const [edgeLabels, setEdgeLabels] = useStored("edgeLabels", false);
  const [mode, setMode] = useStored<DragMode>("dragMode", "select");
  const [hiddenTypes, setHiddenTypes] = useState<string[]>([]);
  const [highlight, setHighlight] = useState<{ nodes: number[]; edges: number[] } | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [menu, setMenu] = useState<{ id: number; x: number; y: number } | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [editId, setEditId] = useState<number | null>(null);
  const [breakout, setBreakout] = useState<Node[] | null>(null);
  const rename = (id: number) => { p.setSelected([id]); setInspOpen(true); setEditId(id); };
  const removeFromGraph = async (ids: number[]) => {
    if (!p.activeGraph || p.activeGraph.main) return;
    try { await api.removeFromGraph(caseId, p.activeGraph.id, ids); p.setSelected([]); p.reload(); say(`Removed ${ids.length} from "${p.activeGraph.name}" (still in the case)`); }
    catch (e) { say(e instanceof Error ? e.message : String(e)); }
  };

  const addEntity = async (type: string, value: string, model?: { x: number; y: number }) => {
    try {
      const n = await api.addEntity(caseId, type, value, p.activeGraph?.id ?? null);
      if (model) graphRef.current?.pin(n.id, model);
      p.reload(); p.setSelected([n.id]);
      return true;
    } catch (e) { say(e instanceof Error ? e.message : String(e)); return false; }
  };

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    setDragOver(false);
    const type = e.dataTransfer.getData(DRAG_MIME);
    if (!type) return;
    e.preventDefault();
    const model = graphRef.current?.toModel(e.clientX, e.clientY);
    const box = e.currentTarget.getBoundingClientRect();
    if (model) setPending({ type, x: e.clientX - box.left, y: e.clientY - box.top, model });
  };

  const selNodes = graph.nodes.filter((n) => selected.includes(n.id));
  const menuNode = menu ? graph.nodes.find((n) => n.id === menu.id) : undefined;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {p.graphs.length > 1 && <div className="flex items-end border-b border-zinc-800 bg-zinc-950 pt-1">
        <GraphTabs caseId={caseId} graphs={p.graphs} activeId={p.activeGraph?.id ?? null} onPick={p.setActiveGraph} reload={p.reload} say={say} /></div>}
      <div className="flex min-h-0 flex-1">
        {paletteOpen && <><div style={{ width: paletteW }} className="shrink-0 border-r border-zinc-800"><EntityPalette onAdd={(t, v) => addEntity(t, v)} disabled={false} /></div>
          <Splitter axis="x" size={paletteW} setSize={setPaletteW} min={180} max={420} /></>}
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex items-center border-b border-zinc-800 bg-zinc-950/60">
            <button className={`${iconBtn} m-1 shrink-0`} onClick={() => setPaletteOpen(!paletteOpen)} title={paletteOpen ? "Hide entity palette" : "Show entity palette"}><Icon name="sidebar" size={15} /></button>
            {p.graphs.length <= 1 && <GraphTabs caseId={caseId} graphs={p.graphs} activeId={p.activeGraph?.id ?? null} onPick={p.setActiveGraph} reload={p.reload} say={say} />}
            <div className="min-w-0 flex-1">
              <GraphToolbar caseId={caseId} nodes={graph.nodes} selected={selected} graph={graphRef} hiddenTypes={hiddenTypes} setHiddenTypes={setHiddenTypes}
                highlight={highlight !== null} setHighlight={setHighlight} say={say} layout={layout} setLayout={setLayout}
                edgeStyle={edgeStyle} setEdgeStyle={setEdgeStyle} edgeLabels={edgeLabels} setEdgeLabels={setEdgeLabels}
                mode={mode} setMode={setMode} onDelete={p.onDelete} />
            </div>
            <button className={`${iconBtn} m-1 shrink-0 -scale-x-100`} onClick={() => setInspOpen(!inspOpen)} title={inspOpen ? "Hide inspector" : "Show inspector"}><Icon name="sidebar" size={15} /></button>
          </div>
          <div className={`relative min-h-0 flex-1 bg-[radial-gradient(circle,var(--n-800)_1px,transparent_1px)] [background-size:22px_22px] ${dragOver ? "outline outline-2 -outline-offset-4 outline-sky-500/60" : ""}`}
            onDragOver={(e) => { if (e.dataTransfer.types.includes(DRAG_MIME)) { e.preventDefault(); setDragOver(true); } }}
            onDragLeave={() => setDragOver(false)} onDrop={onDrop} onContextMenu={(e) => e.preventDefault()}>
            <GraphView ref={graphRef} nodes={graph.nodes} edges={graph.edges} selected={selected} onSelect={p.setSelected}
              onContext={(id, x, y) => setMenu({ id, x, y })} onEdit={rename} hiddenTypes={hiddenTypes} highlight={highlight}
              layout={layout} edgeStyle={edgeStyle} edgeLabels={edgeLabels} mode={mode} onDeleteKey={p.onDelete} onModeKey={setMode} />
            <TypeLegend nodes={graph.nodes} hiddenTypes={hiddenTypes} setHiddenTypes={setHiddenTypes} />
            {graph.nodes.length === 0 && <EmptyState />}
            {pending && <DropInput pending={pending} onCancel={() => setPending(null)}
              onSubmit={async (v) => { if (await addEntity(pending.type, v, pending.model)) setPending(null); }} />}
          </div>
        </div>
        {inspOpen && <><Splitter axis="x" size={inspW} setSize={setInspW} min={260} max={640} invert />
          <aside style={{ width: inspW }} className="shrink-0 border-l border-zinc-800 bg-zinc-950/60">
            <Inspector caseId={caseId} nodes={graph.nodes} edges={graph.edges} selNodes={selNodes} onOpenDossier={p.onOpenDossier} transforms={p.transforms} onRun={p.onRun} onDelete={p.onDelete}
              onSelectType={(t) => graphRef.current?.selectType(t)} editId={editId} setEditId={setEditId} onChanged={p.reload} say={say}
              onBreakOut={p.activeGraph ? () => setBreakout(selNodes) : undefined}
              onRemoveFromGraph={p.activeGraph && !p.activeGraph.main ? () => void removeFromGraph(selected) : undefined} graphName={p.activeGraph?.name} />
          </aside></>}
      </div>
      {p.jobsOpen && <Splitter axis="y" size={jobsH} setSize={setJobsH} min={120} max={Math.round(window.innerHeight * 0.7)} invert />}
      <div style={{ height: p.jobsOpen ? jobsH : 32 }} className="shrink-0">
        <JobsPanel caseId={caseId} focusId={p.focusJob} onFocus={p.setFocusJob} onFinished={p.onJobFinished} open={p.jobsOpen} setOpen={p.setJobsOpen} onRunning={p.onRunning} />
      </div>
      {menu && menuNode && <NodeMenu x={menu.x} y={menu.y} node={menuNode} selCount={selected.length} transforms={p.transforms} onClose={() => setMenu(null)}
        onRun={(id) => { setMenu(null); p.onRun(id); }} onDelete={() => { setMenu(null); p.onDelete(); }}
        onSelectType={() => { setMenu(null); graphRef.current?.selectType(menuNode.type); }}
        onSubject={() => { setMenu(null); api.editEntity(caseId, menuNode.id, { subject: !menuNode.subject }).then(() => { p.reload(); say(menuNode.subject ? "No longer a subject" : `${menuNode.value} is now a subject: see Subjects`); }).catch((e) => say(String(e))); }}
        onDossier={() => { setMenu(null); p.onOpenDossier(menuNode.id); }}
        onRename={() => { setMenu(null); rename(menuNode.id); }}
        onBreakOut={p.activeGraph ? () => { setMenu(null); setBreakout(selected.length > 1 ? selNodes : [menuNode]); } : undefined}
        removeLabel={p.activeGraph && !p.activeGraph.main ? `Remove from "${p.activeGraph.name}"` : undefined}
        onRemove={() => { setMenu(null); void removeFromGraph(selected.length > 1 ? selected : [menuNode.id]); }} />}
      {breakout && p.activeGraph && <BreakOutDialog caseId={caseId} source={p.activeGraph} roots={breakout} onClose={() => setBreakout(null)} say={say}
        onDone={(g, moved) => { setBreakout(null); p.setActiveGraph(g.id); p.setSelected([]); p.reload();
          say(`New graph "${g.name}": ${g.entity_ids.length} entities` + (moved ? `, ${moved} moved out of "${p.activeGraph?.name}"` : "")); }} />}
    </div>
  );
}

function EmptyState() {
  return (
    <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
      <div className="max-w-sm rounded-xl border border-dashed border-zinc-700 bg-zinc-950/80 p-6 text-center">
        <Icon name="share" size={28} className="mx-auto mb-3 text-zinc-600" />
        <div className="font-medium text-zinc-300">This case has no entities yet</div>
        <p className="mt-1 text-sm text-zinc-500">Type a domain, IP or email in <b>Quick add</b>, or drag an entity type from the palette onto this canvas.</p>
      </div>
    </div>
  );
}

function DropInput({ pending, onSubmit, onCancel }: { pending: Pending; onSubmit: (v: string) => void; onCancel: () => void }) {
  const [v, setV] = useState("");
  const st = entityStyle(pending.type);
  const ref = useOutside(onCancel);
  return (
    <div ref={ref} className="absolute z-20 w-72 rounded-lg border border-zinc-700 bg-zinc-900 p-3 shadow-2xl" style={{ left: Math.max(8, pending.x - 20), top: Math.max(8, pending.y - 20) }}>
      <div className="mb-2 flex items-center gap-2 text-xs text-zinc-400">
        <span className="flex h-5 w-5 items-center justify-center rounded-full text-zinc-950" style={{ backgroundColor: st.color }}><Icon name={st.icon} size={11} /></span>New {st.label.toLowerCase()}
      </div>
      <input autoFocus className={`${input} w-full`} placeholder={st.example || "value"} value={v} onChange={(e) => setV(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && v.trim()) onSubmit(v.trim()); if (e.key === "Escape") onCancel(); }} />
      <div className="mt-1.5 text-[11px] text-zinc-500">Enter to add · Esc to cancel</div>
    </div>
  );
}

interface MenuProps {
  x: number; y: number; node: Node; selCount: number; transforms: RunnableTransform[]; onClose: () => void; onRun: (id: string) => void;
  onDelete: () => void; onSelectType: () => void; onRename: () => void; onBreakOut?: () => void; removeLabel?: string; onRemove: () => void;
  onSubject: () => void; onDossier: () => void;
}

/** Right-click menu. Header and actions stay put; the transform list in between scrolls, and the whole menu
 * is kept inside the window (measured after render, so it also fits when the window is short). */
function NodeMenu({ x, y, node, selCount, transforms, onClose, onRun, onDelete, onSelectType, onRename, onBreakOut, removeLabel, onRemove, onSubject, onDossier }: MenuProps) {
  const ref = useOutside(onClose);
  const [pos, setPos] = useState({ left: x, top: y });
  const [q, setQ] = useState("");
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const mine = transforms.filter((t) => t.input_types.includes(node.type));
  const shown = mine.filter((t) => words.every((w) => `${t.name} ${t.plugin}`.toLowerCase().includes(w)));
  const plugins = [...new Set(shown.map((t) => t.plugin))];
  const many = selCount > 1 ? ` (${selCount})` : "";
  useLayoutEffect(() => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    setPos({ left: Math.max(8, Math.min(x, window.innerWidth - r.width - 8)), top: Math.max(8, Math.min(y, window.innerHeight - r.height - 8)) });
  }, [x, y, shown.length]);
  return (
    <div ref={ref} className={`${menuBox} fixed flex w-80 flex-col`} style={{ ...pos, maxHeight: "calc(100vh - 16px)" }} onContextMenu={(e) => e.preventDefault()}>
      <div className="shrink-0 truncate border-b border-zinc-800 px-3 py-1.5 font-mono text-xs text-zinc-400">{node.label && node.label !== node.value ? `${node.label} · ` : ""}{node.value}</div>
      {mine.length > 8 && <input autoFocus className="mx-2 mt-1.5 shrink-0 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-sm outline-none focus:border-sky-500" placeholder={`Filter ${mine.length} transforms…`} value={q} onChange={(e) => setQ(e.target.value)} />}
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        {plugins.map((pl) => (
          <div key={pl}><MenuLabel>{pl}</MenuLabel>
            {shown.filter((t) => t.plugin === pl).map((t) => <MenuItem key={t.id} icon="play" onClick={() => onRun(t.id)} hint={t.passive ? "passive" : "active"}>{t.name}</MenuItem>)}
          </div>
        ))}
        {mine.length === 0 && <p className="px-3 py-2 text-zinc-500">No transforms for {node.type}</p>}
        {mine.length > 0 && shown.length === 0 && <p className="px-3 py-2 text-zinc-500">No match</p>}
      </div>
      <div className="shrink-0 border-t border-zinc-800 pt-1">
        <MenuItem icon="user" onClick={onSubject}>{node.subject ? "Unmark as subject" : "Mark as subject (dossier)"}</MenuItem>
        <MenuItem icon="file" onClick={onDossier}>Open dossier &amp; search launcher</MenuItem>
        <MenuItem icon="edit" onClick={onRename} hint="dbl-click">Rename…</MenuItem>
        {onBreakOut && <MenuItem icon="layers" onClick={onBreakOut}>Break out into new graph…{many}</MenuItem>}
        <MenuItem icon="copy" onClick={() => { void navigator.clipboard?.writeText(node.value); onClose(); }}>Copy value</MenuItem>
        <MenuItem icon="grid" onClick={onSelectType}>Select all {node.type} entities</MenuItem>
        {removeLabel && <MenuItem icon="minus" onClick={onRemove}>{removeLabel}{many}</MenuItem>}
        <MenuItem icon="trash" onClick={onDelete} tone="text-red-300">Delete from case{many}</MenuItem>
      </div>
    </div>
  );
}
