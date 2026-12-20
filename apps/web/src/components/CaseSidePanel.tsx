// Right-hand panel of the Cases page: selection + transforms, case notes, evidence, timeline, report.
import { ReactNode, useEffect, useState } from "react";
import { api, Node, TimelineEvent, TransformInfo } from "../api";
import { btn } from "../ui";
import EvidenceList from "./EvidenceList";
import NotesList from "./NotesList";

type Tab = "selection" | "notes" | "evidence" | "timeline" | "report";
const H = ({ children }: { children: ReactNode }) => <h3 className="mb-1 mt-4 text-sm font-semibold uppercase tracking-wide text-zinc-500">{children}</h3>;

interface Props {
  caseId: number;
  selNodes: Node[];
  transforms: (TransformInfo & { plugin: string })[];
  onRun: (transformId: string) => void;
  onDelete: () => void;
  reloadKey: number;
}

export default function CaseSidePanel({ caseId, selNodes, transforms, onRun, onDelete, reloadKey }: Props) {
  const [tab, setTab] = useState<Tab>("selection");
  return (
    <aside className="flex w-96 flex-col border-l border-zinc-800 bg-zinc-900/60">
      <div className="flex border-b border-zinc-800 text-xs">
        {(["selection", "notes", "evidence", "timeline", "report"] as Tab[]).map((t) => (
          <button key={t} onClick={() => setTab(t)} className={`flex-1 px-2 py-2 capitalize ${tab === t ? "bg-zinc-800 text-sky-300" : "text-zinc-400 hover:bg-zinc-800/60"}`}>{t}</button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-auto p-4">
        {tab === "selection" && <Selection caseId={caseId} selNodes={selNodes} transforms={transforms} onRun={onRun} onDelete={onDelete} />}
        {tab === "notes" && <NotesList caseId={caseId} />}
        {tab === "evidence" && <EvidenceList caseId={caseId} />}
        {tab === "timeline" && <Timeline caseId={caseId} reloadKey={reloadKey} />}
        {tab === "report" && <Report caseId={caseId} />}
      </div>
    </aside>
  );
}

function Selection({ caseId, selNodes, transforms, onRun, onDelete }: Omit<Props, "reloadKey">) {
  if (selNodes.length === 0) return <p className="text-sm text-zinc-500">Click a node (shift-click for several) to see details, transforms, notes and evidence.</p>;
  const one = selNodes.length === 1 ? selNodes[0] : null;
  return (
    <>
      <ul className="space-y-1 text-sm">{selNodes.map((n) => <li key={n.id}><span className="text-zinc-500">{n.type}</span> {n.value}<div className="text-xs text-zinc-600">source: {n.source}</div>
        {Object.entries(n.attrs ?? {}).filter(([, v]) => v !== "" && v !== null).map(([k, v]) => <div key={k} className="text-xs text-zinc-400">{k}: {String(v)}</div>)}</li>)}</ul>
      <H>Transforms</H>
      {transforms.length === 0 && <p className="text-sm text-zinc-500">No transforms for this type yet.</p>}
      <div className="flex flex-col gap-2">
        {transforms.map((t) => (
          <button key={t.id} className={btn + " text-left"} onClick={() => onRun(t.id)} title={t.description}>
            {t.name} <span className={`ml-1 text-xs ${t.passive ? "text-emerald-400" : "text-amber-400"}`}>{t.passive ? "passive" : "active"}</span>
            <div className="text-xs text-zinc-500">{t.plugin}</div>
          </button>
        ))}
      </div>
      {one && <><H>Notes</H><NotesList key={one.id} caseId={caseId} entityId={one.id} /><H>Evidence</H><EvidenceList key={`e${one.id}`} caseId={caseId} entityId={one.id} /></>}
      <button className="mt-4 text-sm text-red-400 hover:text-red-300" onClick={onDelete}>Delete selected</button>
    </>
  );
}

const KIND_COLOR: Record<TimelineEvent["kind"], string> = { entity: "text-sky-300", job: "text-amber-300", note: "text-zinc-200", evidence: "text-emerald-300" };

function Timeline({ caseId, reloadKey }: { caseId: number; reloadKey: number }) {
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  useEffect(() => { api.timeline(caseId).then(setEvents).catch(() => undefined); }, [caseId, reloadKey]);
  return (
    <ol className="space-y-2 text-sm">
      {events.map((e, i) => (
        <li key={i} className="border-l-2 border-zinc-700 pl-2">
          <div className="text-xs text-zinc-500">{new Date(e.ts).toLocaleString()} · {e.kind}{e.source && e.source !== "manual" ? ` · ${e.source}` : ""}</div>
          <div className={`break-words ${KIND_COLOR[e.kind]}`}>{e.text}</div>
        </li>
      ))}
    </ol>
  );
}

function Report({ caseId }: { caseId: number }) {
  return (
    <div className="space-y-3 text-sm">
      <p className="text-zinc-400">A report contains the scope, all entities with details, relationships, notes, the evidence list (with SHA-256 hashes) and job history.</p>
      <a className={`${btn} inline-block`} href={api.reportUrl(caseId, "html")} target="_blank" rel="noreferrer">Open printable report</a>
      <p className="text-xs text-zinc-500">For a PDF: open the printable report, then Print → Save as PDF.</p>
      <a className={`${btn} inline-block`} href={api.reportUrl(caseId, "md")}>Download Markdown</a>
    </div>
  );
}
