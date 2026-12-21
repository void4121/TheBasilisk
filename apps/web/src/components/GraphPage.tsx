// The investigation workspace: entity palette | toolbar + graph | inspector, with the jobs dock below.
// Every panel can be resized (drag the dividers) or collapsed; sizes are remembered per browser.
import { DragEvent, MutableRefObject, useState } from "react";
import { api, Edge, Job, Node } from "../api";
import { entityStyle } from "../entityTypes";
import { Icon } from "../icons";
import { iconBtn, input } from "../ui";
import EntityPalette, { DRAG_MIME } from "./EntityPalette";
import GraphToolbar, { TypeLegend } from "./GraphToolbar";
import GraphView, { DragMode, EdgeStyle, GraphHandle, LayoutName } from "./GraphView";
import Inspector, { RunnableTransform } from "./Inspector";
import JobsPanel from "./JobsPanel";
import { MenuItem, MenuLabel, MenuSep, menuBox, useOutside } from "./Menu";
import Splitter, { useStored } from "./Splitter";

interface Props {
  caseId: number;
  graph: { nodes: Node[]; edges: Edge[] };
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

  const addEntity = async (type: string, value: string, model?: { x: number; y: number }) => {
    try {
      const n = await api.addEntity(caseId, type, value);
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
      <div className="flex min-h-0 flex-1">
        {paletteOpen && <><div style={{ width: paletteW }} className="shrink-0 border-r border-zinc-800"><EntityPalette onAdd={(t, v) => addEntity(t, v)} disabled={false} /></div>
          <Splitter axis="x" size={paletteW} setSize={setPaletteW} min={180} max={420} /></>}
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="flex items-center border-b border-zinc-800 bg-zinc-950/60">
            <button className={`${iconBtn} m-1 shrink-0`} onClick={() => setPaletteOpen(!paletteOpen)} title={paletteOpen ? "Hide entity palette" : "Show entity palette"}><Icon name="sidebar" size={15} /></button>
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
              onContext={(id, x, y) => setMenu({ id, x, y })} hiddenTypes={hiddenTypes} highlight={highlight}
              layout={layout} edgeStyle={edgeStyle} edgeLabels={edgeLabels} mode={mode} onDeleteKey={p.onDelete} onModeKey={setMode} />
            <TypeLegend nodes={graph.nodes} hiddenTypes={hiddenTypes} setHiddenTypes={setHiddenTypes} />
            {graph.nodes.length === 0 && <EmptyState />}
            {pending && <DropInput pending={pending} onCancel={() => setPending(null)}
              onSubmit={async (v) => { if (await addEntity(pending.type, v, pending.model)) setPending(null); }} />}
          </div>
        </div>
        {inspOpen && <><Splitter axis="x" size={inspW} setSize={setInspW} min={260} max={640} invert />
          <aside style={{ width: inspW }} className="shrink-0 border-l border-zinc-800 bg-zinc-950/60">
            <Inspector caseId={caseId} nodes={graph.nodes} selNodes={selNodes} transforms={p.transforms} onRun={p.onRun} onDelete={p.onDelete}
              onSelectType={(t) => graphRef.current?.selectType(t)} />
          </aside></>}
      </div>
      {p.jobsOpen && <Splitter axis="y" size={jobsH} setSize={setJobsH} min={120} max={Math.round(window.innerHeight * 0.7)} invert />}
      <div style={{ height: p.jobsOpen ? jobsH : 32 }} className="shrink-0">
        <JobsPanel caseId={caseId} focusId={p.focusJob} onFocus={p.setFocusJob} onFinished={p.onJobFinished} open={p.jobsOpen} setOpen={p.setJobsOpen} onRunning={p.onRunning} />
      </div>
      {menu && menuNode && <NodeMenu x={menu.x} y={menu.y} node={menuNode} transforms={p.transforms} onClose={() => setMenu(null)}
        onRun={(id) => { setMenu(null); p.onRun(id); }} onDelete={() => { setMenu(null); p.onDelete(); }}
        onSelectType={() => { setMenu(null); graphRef.current?.selectType(menuNode.type); }} />}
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

interface MenuProps { x: number; y: number; node: Node; transforms: RunnableTransform[]; onClose: () => void; onRun: (id: string) => void; onDelete: () => void; onSelectType: () => void }

function NodeMenu({ x, y, node, transforms, onClose, onRun, onDelete, onSelectType }: MenuProps) {
  const ref = useOutside(onClose);
  const mine = transforms.filter((t) => t.input_types.includes(node.type));
  const plugins = [...new Set(mine.map((t) => t.plugin))];
  const top = Math.min(y, window.innerHeight - 40 - Math.min(420, 90 + mine.length * 30));
  return (
    <div ref={ref} className={`${menuBox} fixed max-h-[420px] w-72 overflow-auto`} style={{ left: Math.min(x, window.innerWidth - 300), top: Math.max(8, top) }} onContextMenu={(e) => e.preventDefault()}>
      <div className="truncate border-b border-zinc-800 px-3 py-1.5 font-mono text-xs text-zinc-400">{node.value}</div>
      {plugins.map((pl) => (
        <div key={pl}><MenuLabel>{pl}</MenuLabel>
          {mine.filter((t) => t.plugin === pl).map((t) => <MenuItem key={t.id} icon="play" onClick={() => onRun(t.id)} hint={t.passive ? "passive" : "active"}>{t.name}</MenuItem>)}
        </div>
      ))}
      {mine.length === 0 && <p className="px-3 py-2 text-zinc-500">No transforms for {node.type}</p>}
      <MenuSep />
      <MenuItem icon="copy" onClick={() => { void navigator.clipboard?.writeText(node.value); onClose(); }}>Copy value</MenuItem>
      <MenuItem icon="grid" onClick={onSelectType}>Select all {node.type} entities</MenuItem>
      <MenuItem icon="trash" onClick={onDelete} tone="text-red-300">Delete</MenuItem>
    </div>
  );
}
