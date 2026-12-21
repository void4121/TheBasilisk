// Links of one entity with the analyst's rating (confirmed / likely / possible / ruled out) and a reason, plus
// a small form to link it to another entity by hand (ADR 0018).
import { FormEvent, useState } from "react";
import { api, Confidence, Edge, Node } from "../api";
import { CONFIDENCES, confTone } from "../confidence";
import { entityStyle } from "../entityTypes";
import { Icon } from "../icons";
import { btn, input } from "../ui";

interface Props { caseId: number; node: Node; nodes: Node[]; edges: Edge[]; onChanged: () => void; say: (m: string) => void }

export default function LinkList({ caseId, node, nodes, edges, onChanged, say }: Props) {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const mine = edges.filter((e) => e.source === node.id || e.target === node.id);
  const fail = (e: unknown) => say(e instanceof Error ? e.message : String(e));
  const rate = (e: Edge, patch: { confidence?: Confidence; note?: string }) => api.rateEdge(caseId, e.id, patch).then(onChanged).catch(fail);
  return (
    <div className="space-y-2 text-sm">
      {mine.length === 0 && <p className="text-zinc-500">No links yet.</p>}
      {mine.slice(0, 300).map((e) => {
        const out = e.source === node.id;
        const other = byId.get(out ? e.target : e.source);
        const st = entityStyle(other?.type ?? "");
        return (
          <div key={e.id} className="rounded-md border border-zinc-800 bg-zinc-900/60 p-2">
            <div className="flex items-center gap-2">
              <span className="text-xs text-zinc-500">{out ? "→" : "←"} {e.type}</span>
              <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: st.color }} />
              <span className="min-w-0 flex-1 truncate font-mono text-xs" title={other?.value}>{other ? other.label || other.value : "(not in this graph)"}</span>
              <button className="text-zinc-600 hover:text-red-400" title="Delete this link" onClick={() => { if (confirm("Delete this link?")) api.deleteEdge(caseId, e.id).then(onChanged).catch(fail); }}>
                <Icon name="x" size={13} /></button>
            </div>
            <div className="mt-1.5 flex items-center gap-2">
              <select className={`${input} py-0.5 text-xs ${confTone(e.confidence)}`} value={e.confidence ?? ""} title={CONFIDENCES.find((c) => c.id === (e.confidence ?? ""))?.help}
                onChange={(ev) => void rate(e, { confidence: ev.target.value as Confidence })}>
                {CONFIDENCES.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
              </select>
              <NoteField value={e.note ?? ""} onSave={(note) => void rate(e, { note })} />
            </div>
            {e.origin && e.origin !== "manual" && <div className="mt-1 text-[11px] text-zinc-600">found by {e.origin}</div>}
          </div>
        );
      })}
      <LinkForm caseId={caseId} node={node} nodes={nodes} onChanged={onChanged} say={say} />
    </div>
  );
}

function NoteField({ value, onSave }: { value: string; onSave: (v: string) => void }) {
  const [v, setV] = useState(value);
  const save = () => { if (v.trim() !== value) onSave(v.trim()); };
  return <input className={`${input} min-w-0 flex-1 py-0.5 text-xs`} placeholder="why? (e.g. same profile photo)" value={v}
    onChange={(e) => setV(e.target.value)} onBlur={save} onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />;
}

function LinkForm({ caseId, node, nodes, onChanged, say }: Omit<Props, "edges">) {
  const [open, setOpen] = useState(false);
  const [target, setTarget] = useState("");
  const [type, setType] = useState("related_to");
  const [conf, setConf] = useState<Confidence>("");
  const others = nodes.filter((n) => n.id !== node.id);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const t = others.find((n) => n.value === target.trim() || `${n.value} (${n.type})` === target.trim());
    if (!t) { say("Pick an entity of this case from the list"); return; }
    try { await api.addEdge(caseId, node.id, t.id, type.trim() || "related_to", conf); setTarget(""); setOpen(false); onChanged(); }
    catch (err) { say(err instanceof Error ? err.message : String(err)); }
  };
  if (!open) return <button className="inline-flex items-center gap-1 text-xs text-zinc-400 hover:text-zinc-200" onClick={() => setOpen(true)}><Icon name="plus" size={13} />Link to another entity…</button>;
  return (
    <form onSubmit={submit} className="space-y-1.5 rounded-md border border-zinc-700 p-2">
      <input autoFocus list="link-targets" className={`${input} w-full text-xs`} placeholder="entity value…" value={target} onChange={(e) => setTarget(e.target.value)} />
      <datalist id="link-targets">{others.slice(0, 1000).map((n) => <option key={n.id} value={`${n.value} (${n.type})`} />)}</datalist>
      <div className="flex gap-1.5">
        <input className={`${input} min-w-0 flex-1 text-xs`} value={type} onChange={(e) => setType(e.target.value)} title="link type, e.g. uses, works_at, relative_of" />
        <select className={`${input} text-xs`} value={conf} onChange={(e) => setConf(e.target.value as Confidence)}>{CONFIDENCES.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}</select>
      </div>
      <div className="flex justify-end gap-1.5"><button type="button" className={btn} onClick={() => setOpen(false)}>Cancel</button><button className={btn}>Link</button></div>
    </form>
  );
}
