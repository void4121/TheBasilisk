// Right-hand panel of the graph: case overview when nothing is selected, otherwise details of the
// selection, the transforms that apply to it, and the selected entity's notes and evidence.
import { FormEvent, ReactNode, useMemo, useState } from "react";
import { api, Edge, Node, TransformInfo } from "../api";
import { CRITICALITIES, crit } from "../criticality";
import { entityStyle } from "../entityTypes";
import { Icon } from "../icons";
import { btn, input, primary, sectionTitle } from "../ui";
import EvidenceList from "./EvidenceList";
import LinkList from "./LinkList";
import NotesList from "./NotesList";

export type RunnableTransform = TransformInfo & { plugin: string };

interface Props {
  caseId: number;
  nodes: Node[];
  edges: Edge[];
  selNodes: Node[];
  transforms: RunnableTransform[];
  onRun: (transformId: string) => void;
  onDelete: () => void;
  onSelectType: (type: string) => void;
  /** Entity whose rename form is open (set by double-click / context menu), or null. */
  editId: number | null;
  setEditId: (id: number | null) => void;
  onChanged: () => void;
  say: (msg: string) => void;
  onBreakOut?: () => void;
  onRemoveFromGraph?: () => void;
  graphName?: string;
  onOpenDossier?: (id: number) => void;
}

function Section({ title, children, defaultOpen = true, right }: { title: string; children: ReactNode; defaultOpen?: boolean; right?: ReactNode }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="border-b border-zinc-800">
      <div className="flex items-center px-4 py-2.5">
        <button className={`${sectionTitle} flex flex-1 items-center gap-1 text-left hover:text-zinc-300`} onClick={() => setOpen(!open)}>
          <Icon name={open ? "down" : "right"} size={13} />{title}
        </button>{right}
      </div>
      {open && <div className="px-4 pb-4">{children}</div>}
    </section>
  );
}

export default function Inspector(p: Props) {
  if (p.selNodes.length === 0) return <Overview nodes={p.nodes} onSelectType={p.onSelectType} />;
  const one = p.selNodes.length === 1 ? p.selNodes[0] : null;
  return (
    <div className="flex h-full flex-col overflow-y-auto">
      {one ? <Details key={one.id} caseId={p.caseId} node={one} editing={p.editId === one.id} setEditing={(on) => p.setEditId(on ? one.id : null)} onChanged={p.onChanged} say={p.say} onOpenDossier={p.onOpenDossier} />
        : <Multi nodes={p.selNodes} />}
      {one && <Section title={`Links (${p.edges.filter((e) => e.source === one.id || e.target === one.id).length})`} defaultOpen={one.subject || one.type === "person"}>
        <LinkList key={one.id} caseId={p.caseId} node={one} nodes={p.nodes} edges={p.edges} onChanged={p.onChanged} say={p.say} /></Section>}
      <Section title={`Transforms (${p.transforms.length})`}><Transforms transforms={p.transforms} onRun={p.onRun} /></Section>
      {one && <Section title="Notes" defaultOpen={false}><NotesList key={one.id} caseId={p.caseId} entityId={one.id} /></Section>}
      {one && <Section title="Evidence" defaultOpen={false}><EvidenceList key={`e${one.id}`} caseId={p.caseId} entityId={one.id} /></Section>}
      <div className="flex flex-col items-start gap-2 p-4 text-sm">
        {p.onBreakOut && <button className="inline-flex items-center gap-1.5 text-zinc-300 hover:text-zinc-100" onClick={p.onBreakOut} title="Put this and everything linked below it in its own graph">
          <Icon name="layers" size={14} />Break out into new graph</button>}
        {p.onRemoveFromGraph && <button className="inline-flex items-center gap-1.5 text-zinc-300 hover:text-zinc-100" onClick={p.onRemoveFromGraph}>
          <Icon name="minus" size={14} />Remove from "{p.graphName}" (keep in case)</button>}
        <button className="inline-flex items-center gap-1.5 text-red-400 hover:text-red-300" onClick={p.onDelete}>
          <Icon name="trash" size={14} />Delete {one ? "entity" : `${p.selNodes.length} entities`} from case
        </button>
      </div>
    </div>
  );
}

interface DetailsProps { caseId: number; node: Node; editing: boolean; setEditing: (on: boolean) => void; onChanged: () => void; say: (m: string) => void; onOpenDossier?: (id: number) => void }

function Details({ caseId, node, editing, setEditing, onChanged, say, onOpenDossier }: DetailsProps) {
  const st = entityStyle(node.type);
  const attrs = Object.entries(node.attrs ?? {}).filter(([, v]) => v !== "" && v !== null && v !== undefined);
  const [copied, setCopied] = useState(false);
  const copy = () => { void navigator.clipboard?.writeText(node.value).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1200); }); };
  return (
    <div className="border-b border-zinc-800 p-4">
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-zinc-950" style={{ backgroundColor: st.color }}><Icon name={st.icon} size={20} /></span>
        <div className="min-w-0 flex-1">
          <div className="text-xs text-zinc-500">{st.label}</div>
          <div className="break-all font-mono text-sm text-zinc-100">{node.value}</div>
          {node.label && node.label !== node.value && <div className="text-xs text-zinc-400">{node.label}</div>}
        </div>
        <button className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" onClick={() => setEditing(!editing)} title="Rename (or double-click the node)"><Icon name="edit" size={15} /></button>
        <button className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" onClick={copy} title="Copy value"><Icon name={copied ? "check" : "copy"} size={15} /></button>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
        <button className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 ${node.subject ? "border-yellow-500/60 bg-yellow-500/10 text-yellow-300" : "border-zinc-700 text-zinc-400 hover:text-zinc-200"}`}
          title="A subject is a person or organization this case is about: it gets a dossier"
          onClick={() => api.editEntity(caseId, node.id, { subject: !node.subject }).then(onChanged).catch((e) => say(String(e)))}>
          <Icon name="user" size={12} />{node.subject ? "Subject" : "Mark as subject"}</button>
        {onOpenDossier && <button className="inline-flex items-center gap-1 text-zinc-400 hover:text-zinc-200" onClick={() => onOpenDossier(node.id)}><Icon name="file" size={12} />Open dossier</button>}
        <label className="inline-flex items-center gap-1 rounded-full border border-zinc-700 py-0.5 pl-2 pr-1" title="Asset criticality: how much a compromise of this asset matters (shown on Attack surface)">
          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: crit(node.criticality).dot }} />
          <select className="cursor-pointer bg-transparent text-xs text-zinc-300 outline-none [&>option]:bg-zinc-900"
            value={node.criticality ?? ""} onChange={(e) => api.editEntity(caseId, node.id, { criticality: e.target.value as Node["criticality"] }).then(onChanged).catch((err) => say(String(err)))}>
            {CRITICALITIES.map((c) => <option key={c.id} value={c.id}>{c.id ? c.label : "Criticality…"}</option>)}
          </select>
        </label>
      </div>
      {editing && <EditForm caseId={caseId} node={node} onDone={(changed) => { setEditing(false); if (changed) onChanged(); }} say={say} />}
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
        <dt className="text-zinc-500">source</dt><dd className="text-zinc-300">{node.source}</dd>
        {attrs.map(([k, v]) => <Attr key={k} k={k} v={v} />)}
      </dl>
    </div>
  );
}

function EditForm({ caseId, node, onDone, say }: { caseId: number; node: Node; onDone: (changed: boolean) => void; say: (m: string) => void }) {
  const [value, setValue] = useState(node.value);
  const [label, setLabel] = useState(node.label && node.label !== node.value ? node.label : "");
  const [busy, setBusy] = useState(false);
  const save = async (e: FormEvent) => {
    e.preventDefault();
    const oldLabel = node.label && node.label !== node.value ? node.label : "";
    const patch = { ...(value.trim() !== node.value ? { value: value.trim() } : {}), ...(label.trim() !== oldLabel ? { label: label.trim() } : {}) };
    if (Object.keys(patch).length === 0) { onDone(false); return; }
    setBusy(true);
    try { await api.editEntity(caseId, node.id, patch); onDone(true); }
    catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.startsWith("this case already has") && confirm(`${msg}.\n\nMerge this entity into it? Links, notes, evidence and graph tabs move over; this one is removed.`)) {
        try { await api.editEntity(caseId, node.id, { ...patch, merge: true }); say("Merged"); onDone(true); return; }
        catch (e2) { say(e2 instanceof Error ? e2.message : String(e2)); }
      } else say(msg);
      setBusy(false);
    }
  };
  return (
    <form onSubmit={save} className="mt-3 space-y-2 rounded-lg border border-zinc-700 bg-zinc-900 p-3" onKeyDown={(e) => { if (e.key === "Escape") onDone(false); }}>
      <label className="block"><span className="mb-1 block text-xs text-zinc-500">Value <span className="text-zinc-600">(what transforms use)</span></span>
        <input autoFocus className={`${input} w-full font-mono`} value={value} onChange={(e) => setValue(e.target.value)} onFocus={(e) => e.target.select()} /></label>
      <label className="block"><span className="mb-1 block text-xs text-zinc-500">Display name <span className="text-zinc-600">(optional, shown on the graph)</span></span>
        <input className={`${input} w-full`} value={label} placeholder={value} onChange={(e) => setLabel(e.target.value)} /></label>
      <div className="flex justify-end gap-2 pt-1"><button type="button" className={btn} onClick={() => onDone(false)}>Cancel</button>
        <button type="submit" className={primary} disabled={busy || !value.trim()}>Save</button></div>
    </form>
  );
}

function Attr({ k, v }: { k: string; v: unknown }) {
  const text = typeof v === "object" ? JSON.stringify(v) : String(v);
  return <><dt className="text-zinc-500">{k}</dt><dd className="max-h-32 overflow-auto whitespace-pre-wrap break-all text-zinc-300">{text}</dd></>;
}

function Multi({ nodes }: { nodes: Node[] }) {
  const byType = Object.entries(nodes.reduce<Record<string, number>>((a, n) => ({ ...a, [n.type]: (a[n.type] ?? 0) + 1 }), {}));
  return (
    <div className="border-b border-zinc-800 p-4">
      <div className="mb-2 text-sm text-zinc-200">{nodes.length} entities selected</div>
      <div className="flex flex-wrap gap-1.5">{byType.map(([t, n]) => <TypeChip key={t} type={t} count={n} />)}</div>
      <ul className="mt-3 max-h-48 space-y-0.5 overflow-auto font-mono text-xs text-zinc-400">{nodes.slice(0, 200).map((n) => <li key={n.id} className="truncate">{n.value}</li>)}</ul>
    </div>
  );
}

const TypeChip = ({ type, count, onClick }: { type: string; count: number; onClick?: () => void }) => {
  const st = entityStyle(type);
  return (
    <button onClick={onClick} disabled={!onClick} className="inline-flex items-center gap-1.5 rounded-full border border-zinc-800 bg-zinc-900 py-0.5 pl-1 pr-2 text-xs text-zinc-300 enabled:hover:border-zinc-600">
      <span className="flex h-4 w-4 items-center justify-center rounded-full text-zinc-950" style={{ backgroundColor: st.color }}><Icon name={st.icon} size={10} /></span>
      {st.label}<span className="text-zinc-500">{count}</span>
    </button>
  );
};

function Transforms({ transforms, onRun }: { transforms: RunnableTransform[]; onRun: (id: string) => void }) {
  const [q, setQ] = useState("");
  const groups = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const hit = transforms.filter((t) => words.every((w) => `${t.name} ${t.plugin} ${t.description}`.toLowerCase().includes(w)));
    return [...new Set(hit.map((t) => t.plugin))].map((pl) => ({ pl, items: hit.filter((t) => t.plugin === pl) }));
  }, [transforms, q]);
  if (transforms.length === 0) return <p className="text-sm text-zinc-500">No transforms accept this entity type yet.</p>;
  return (
    <div className="space-y-3">
      {transforms.length > 5 && <input className={`${input} w-full`} placeholder="Filter transforms…" value={q} onChange={(e) => setQ(e.target.value)} />}
      {groups.map(({ pl, items }) => (
        <div key={pl}>
          <div className="mb-1 text-xs text-zinc-500">{pl}</div>
          <div className="space-y-1">
            {items.map((t) => (
              <button key={t.id} onClick={() => onRun(t.id)} title={t.description}
                className="group flex w-full items-center gap-2 rounded-md border border-zinc-800 bg-zinc-900 px-2.5 py-2 text-left text-sm hover:border-zinc-600 hover:bg-zinc-800">
                <Icon name="play" size={12} className="text-zinc-500 group-hover:text-sky-400" />
                <span className="flex-1 truncate">{t.name}</span>
                <span className={`rounded px-1.5 text-[10px] font-medium uppercase ${t.passive ? "bg-emerald-950 text-emerald-400" : "bg-amber-950 text-amber-400"}`}>{t.passive ? "passive" : "active"}</span>
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function Overview({ nodes, onSelectType }: { nodes: Node[]; onSelectType: (t: string) => void }) {
  const counts = Object.entries(nodes.reduce<Record<string, number>>((a, n) => ({ ...a, [n.type]: (a[n.type] ?? 0) + 1 }), {})).sort((a, b) => b[1] - a[1]);
  return (
    <div className="h-full overflow-y-auto p-4">
      <div className={`${sectionTitle} mb-2`}>Case overview</div>
      <div className="mb-1 text-2xl font-semibold">{nodes.length}<span className="ml-1.5 text-sm font-normal text-zinc-500">entities</span></div>
      {counts.length > 0 && <p className="mb-2 text-xs text-zinc-500">Click a type to select all of them.</p>}
      <div className="flex flex-wrap gap-1.5">{counts.map(([t, n]) => <TypeChip key={t} type={t} count={n} onClick={() => onSelectType(t)} />)}</div>
      <div className="mt-6 space-y-2 rounded-lg border border-zinc-800 bg-zinc-900/60 p-3 text-xs leading-5 text-zinc-400">
        <div className="font-medium text-zinc-300">Tips</div>
        <p>Click a node to inspect it. In <b>Select</b> mode drag a box on empty canvas to select several (Shift-click adds); drag any selected node to move them all. <b>Delete</b> removes the selection.</p>
        <p>Zoom with the wheel, pan with the middle mouse button or Space+drag. Keys: V select, H pan, Ctrl+A all, Esc clear, 0 fit, +/- zoom.</p>
        <p>Right-click a node to run a transform on it, rename it or <b>break it out</b> into its own graph. Double-click a node to rename it.</p>
        <p>Ctrl+K searches entities, cases and commands.</p>
      </div>
    </div>
  );
}
