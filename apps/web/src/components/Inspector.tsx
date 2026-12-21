// Right-hand panel of the graph: case overview when nothing is selected, otherwise details of the
// selection, the transforms that apply to it, and the selected entity's notes and evidence.
import { ReactNode, useMemo, useState } from "react";
import type { Node, TransformInfo } from "../api";
import { entityStyle } from "../entityTypes";
import { Icon } from "../icons";
import { input, sectionTitle } from "../ui";
import EvidenceList from "./EvidenceList";
import NotesList from "./NotesList";

export type RunnableTransform = TransformInfo & { plugin: string };

interface Props {
  caseId: number;
  nodes: Node[];
  selNodes: Node[];
  transforms: RunnableTransform[];
  onRun: (transformId: string) => void;
  onDelete: () => void;
  onSelectType: (type: string) => void;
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
      {one ? <Details node={one} /> : <Multi nodes={p.selNodes} />}
      <Section title={`Transforms (${p.transforms.length})`}><Transforms transforms={p.transforms} onRun={p.onRun} /></Section>
      {one && <Section title="Notes" defaultOpen={false}><NotesList key={one.id} caseId={p.caseId} entityId={one.id} /></Section>}
      {one && <Section title="Evidence" defaultOpen={false}><EvidenceList key={`e${one.id}`} caseId={p.caseId} entityId={one.id} /></Section>}
      <div className="p-4">
        <button className="inline-flex items-center gap-1.5 text-sm text-red-400 hover:text-red-300" onClick={p.onDelete}>
          <Icon name="trash" size={14} />Delete {one ? "entity" : `${p.selNodes.length} entities`}
        </button>
      </div>
    </div>
  );
}

function Details({ node }: { node: Node }) {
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
        <button className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" onClick={copy} title="Copy value"><Icon name={copied ? "right" : "copy"} size={15} /></button>
      </div>
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
        <dt className="text-zinc-500">source</dt><dd className="text-zinc-300">{node.source}</dd>
        {attrs.map(([k, v]) => <Attr key={k} k={k} v={v} />)}
      </dl>
    </div>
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
        <p>Right-click a node to run a transform on it.</p>
        <p>Ctrl+K searches entities, cases and commands.</p>
      </div>
    </div>
  );
}
