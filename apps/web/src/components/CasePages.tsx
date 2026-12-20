// Full-page case views reached from the sidebar: all notes, all evidence, and the report.
import { api, Case } from "../api";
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
      <Header icon="clip" title="Evidence" text="Screenshots, exports and raw files. Each file is stored with its SHA-256 hash and is only ever downloaded, never opened in the browser." />
      <div className={card}><EvidenceList caseId={c.id} /></div>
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
      </div>
    </div>
  );
}
