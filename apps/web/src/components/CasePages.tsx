// Full-page case views reached from the sidebar: all notes, all evidence, and the report.
import { useEffect, useState } from "react";
import { api, Activity, Case } from "../api";
import { Icon } from "../icons";
import { btn, card, page } from "../ui";
import EvidenceList from "./EvidenceList";
import NotesList from "./NotesList";

const Header = ({ icon, title, text }: { icon: string; title: string; text: string }) => (
  <div className="flex items-start gap-3">
    <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-zinc-800 text-zinc-300"><Icon name={icon} size={20} /></span>
    <div><h1 className="text-xl font-semibold">{title}</h1><p className="text-sm text-zinc-400">{text}</p></div>
  </div>
);

export function NotesPage({ c }: { c: Case }) {
  return (
    <div className={page}>
      <Header icon="file" title="Notes" text={`All notes of "${c.name}". Notes on a single entity are also shown in the graph's inspector.`} />
      <div className={card}><NotesList caseId={c.id} /></div>
    </div>
  );
}

export function EvidencePage({ c }: { c: Case }) {
  return (
    <div className={page}>
      <Header icon="clip" title="Evidence" text="Web captures, screenshots, exports and raw files. Each file is stored with its SHA-256 hash and is only ever downloaded, never opened in the browser." />
      <div className={card}><EvidenceList caseId={c.id} showCapture /></div>
    </div>
  );
}

export function ReportPage({ c }: { c: Case }) {
  return (
    <div className={page}>
      <Header icon="printer" title="Report" text="Scope, every entity with details, relationships, notes, the evidence list (with hashes) and job history." />
      <div className="grid gap-4 md:grid-cols-2">
        <div className={card}>
          <div className="mb-1 font-medium">Printable HTML / PDF</div>
          <p className="mb-3 text-sm text-zinc-400">Opens in a new tab. For a PDF use Print → Save as PDF.</p>
          <a className={btn} href={api.reportUrl(c.id, "html")} target="_blank" rel="noreferrer"><Icon name="printer" size={14} />Open printable report</a>
        </div>
        <div className={card}>
          <div className="mb-1 font-medium">Markdown</div>
          <p className="mb-3 text-sm text-zinc-400">For pasting into your own report template.</p>
          <a className={btn} href={api.reportUrl(c.id, "md")}><Icon name="upload" size={14} className="rotate-180" />Download Markdown</a>
        </div>
        <div className={`${card} md:col-span-2`}>
          <div className="mb-1 font-medium">Client version: confirmed findings only</div>
          <p className="mb-3 text-sm text-zinc-400">Only links you rated <b>confirmed</b>, the entities they connect and the subjects, with evidence on those.
            Unconfirmed leads, job history and the activity log are left out. Ruled-out links are listed separately in both versions.</p>
          <div className="flex gap-2">
            <a className={btn} href={api.reportUrl(c.id, "html", true)} target="_blank" rel="noreferrer"><Icon name="printer" size={14} />Printable (confirmed only)</a>
            <a className={btn} href={api.reportUrl(c.id, "md", true)}>Markdown (confirmed only)</a>
          </div>
        </div>
      </div>
      <ActivityLog c={c} />
    </div>
  );
}

function ActivityLog({ c }: { c: Case }) {
  const [rows, setRows] = useState<Activity[] | null>(null);
  useEffect(() => { api.activity(c.id).then(setRows).catch(() => setRows([])); }, [c.id]);
  return (
    <div className={card}>
      <div className="mb-1 font-medium">Activity log</div>
      <p className="mb-3 text-sm text-zinc-400">Who did what in this case (entities, links and ratings, runs, captures, reports). Printed at the end of the full report.</p>
      {rows === null ? <p className="text-sm text-zinc-500">Loading…</p> : rows.length === 0 ? <p className="text-sm text-zinc-500">Nothing yet.</p> : (
        <div className="max-h-96 overflow-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-zinc-900 text-zinc-500"><tr><th className="py-1 pr-3 font-normal">time</th><th className="pr-3 font-normal">who</th><th className="pr-3 font-normal">action</th><th className="font-normal">detail</th></tr></thead>
            <tbody>{rows.map((r, i) => (
              <tr key={i} className="border-t border-zinc-800 align-top"><td className="whitespace-nowrap py-1 pr-3 text-zinc-500">{new Date(r.ts).toLocaleString()}</td>
                <td className="pr-3 text-zinc-400">{r.actor || "-"}</td><td className="whitespace-nowrap pr-3 font-mono text-zinc-300">{r.action}</td><td className="break-all text-zinc-300">{r.detail}</td></tr>))}</tbody>
          </table>
        </div>)}
    </div>
  );
}
