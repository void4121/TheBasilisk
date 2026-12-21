// One subject's dossier: everything linked to it, grouped by kind, with the rating and reason of each link.
import { useState } from "react";
import { api, Confidence, Dossier as DossierData, DossierItem } from "../../api";
import { CONFIDENCES, confTone } from "../../confidence";
import { entityStyle } from "../../entityTypes";
import { Icon } from "../../icons";
import { card, input } from "../../ui";

interface Props { caseId: number; data: DossierData; onChanged: () => void; say: (m: string) => void; onShow: (id: number) => void; onLaunch: (type: string, value: string) => void }

export default function Dossier({ caseId, data, onChanged, say, onShow, onLaunch }: Props) {
  if (data.sections.length === 0) return (
    <div className={`${card} text-sm text-zinc-400`}>
      Nothing is linked to this subject yet. Run transforms on it in the graph (right-click → e.g. <i>Person → likely usernames</i>,
      then <i>maigret</i> on a username), or add what you find by hand with <b>Add a finding</b>.
    </div>
  );
  return (
    <div className="space-y-4">
      {data.sections.map((s) => (
        <section key={s.key} className={card}>
          <h3 className="mb-2 flex items-center gap-2 font-medium">{s.title}<span className="text-xs font-normal text-zinc-500">{s.items.length}</span></h3>
          <div className="divide-y divide-zinc-800/80">
            {s.items.map((it) => <Row key={it.entity.id} caseId={caseId} it={it} onChanged={onChanged} say={say} onShow={onShow} onLaunch={onLaunch} />)}
          </div>
        </section>
      ))}
      {data.ruled_out > 0 && <p className="text-xs text-zinc-500">{data.ruled_out} item(s) ruled out and hidden. Tick “show ruled out” to see them.</p>}
    </div>
  );
}

function Row({ caseId, it, onChanged, say, onShow, onLaunch }: { it: DossierItem } & Omit<Props, "data">) {
  const st = entityStyle(it.entity.type);
  const [note, setNote] = useState(it.via.note ?? "");
  const [busy, setBusy] = useState(false);
  const fail = (e: unknown) => say(e instanceof Error ? e.message : String(e));
  const rate = (patch: { confidence?: Confidence; note?: string }) => api.rateEdge(caseId, it.via.id, patch).then(onChanged).catch(fail);
  const web = /^https?:\/\//i.test(it.entity.value);
  const capture = async () => {
    setBusy(true);
    try { const f = await api.capture(caseId, it.entity.value, it.entity.id); say(`Captured ${f.length} file(s) into Evidence`); onChanged(); } catch (e) { fail(e); }
    setBusy(false);
  };
  const attrs = Object.entries(it.entity.attrs ?? {}).filter(([k, v]) => v !== "" && v !== null && !["screenshot"].includes(k)).slice(0, 6);
  return (
    <div className="py-2.5">
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-zinc-950" style={{ backgroundColor: st.color }} title={st.label}><Icon name={st.icon} size={12} /></span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            {web ? <a className="truncate font-mono text-sm text-sky-300 hover:underline" href={it.entity.value} target="_blank" rel="noreferrer noopener">{it.entity.label || it.entity.value}</a>
              : <span className="truncate font-mono text-sm">{it.entity.label || it.entity.value}</span>}
            {it.notes > 0 && <span className="text-[11px] text-zinc-500" title="notes">✎{it.notes}</span>}
            {it.evidence > 0 && <span className="text-[11px] text-emerald-500" title="evidence files (captures)"><Icon name="clip" size={11} className="inline" />{it.evidence}</span>}
          </div>
          <div className="truncate text-[11px] text-zinc-500" title={it.path.join(" → ")}>
            {it.hops > 1 ? `via ${it.path.slice(1, -1).join(" → ")} · ` : ""}{it.via.type}{it.via.origin && it.via.origin !== "manual" ? ` · found by ${it.via.origin}` : ""}
          </div>
          {attrs.length > 0 && <div className="mt-0.5 truncate text-[11px] text-zinc-500">{attrs.map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ")}</div>}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <button className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" title="Search launcher for this item" onClick={() => onLaunch(it.entity.type, it.entity.value)}><Icon name="search" size={13} /></button>
          {web && <button className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200 disabled:opacity-40" disabled={busy} title="Capture this page as evidence" onClick={() => void capture()}><Icon name="save" size={13} /></button>}
          <button className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" title="Show in graph" onClick={() => onShow(it.entity.id)}><Icon name="share" size={13} /></button>
        </div>
      </div>
      <div className="ml-8 mt-1.5 flex items-center gap-2">
        <select className={`${input} py-0.5 text-xs ${confTone(it.via.confidence)}`} value={it.via.confidence ?? ""}
          title={it.hops > 1 ? "Rates the last link of the chain shown above" : CONFIDENCES.find((c) => c.id === (it.via.confidence ?? ""))?.help}
          onChange={(e) => void rate({ confidence: e.target.value as Confidence })}>
          {CONFIDENCES.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
        </select>
        <input className={`${input} min-w-0 flex-1 py-0.5 text-xs`} placeholder="why? (source, what matches)" value={note} onChange={(e) => setNote(e.target.value)}
          onBlur={() => { if (note.trim() !== (it.via.note ?? "")) void rate({ note: note.trim() }); }} onKeyDown={(e) => { if (e.key === "Enter") (e.target as HTMLInputElement).blur(); }} />
      </div>
    </div>
  );
}
