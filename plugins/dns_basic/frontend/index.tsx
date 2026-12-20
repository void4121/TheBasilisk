// Reference plugin tab. Plugin frontends import ONLY "@osint/plugin-ui" (like backends import only app.sdk).
import { callAction, definePlugin, host, TabProps, ui, useState } from "@osint/plugin-ui";

interface Found { type: string; value: string }

function BulkImport({ pluginId, caseId, currentCase, refreshGraph }: TabProps) {
  const [text, setText] = useState("");
  const [found, setFound] = useState<Found[]>([]);
  const [skip, setSkip] = useState<Set<number>>(new Set());
  const [msg, setMsg] = useState("");

  const extract = async () => {
    try {
      const r = await callAction<{ entities: Found[] }>(pluginId, "extract", { text }, caseId);
      setFound(r.entities); setSkip(new Set()); setMsg(`${r.entities.length} found`);
    } catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  };
  const add = async () => {
    if (caseId === null) return;
    const chosen = found.filter((_, i) => !skip.has(i));
    for (const f of chosen) await host.addEntity(caseId, f.type, f.value);
    refreshGraph(); setMsg(`Added ${chosen.length} entities to "${currentCase?.name}"`); setFound([]); setText("");
  };
  const toggle = (i: number) => setSkip((s) => { const n = new Set(s); if (n.has(i)) n.delete(i); else n.add(i); return n; });

  return (
    <div className="max-w-3xl space-y-3 p-6">
      <h1 className="text-xl font-semibold">Bulk import</h1>
      <p className="text-sm text-zinc-400">Paste any text (emails, a web page, notes). Emails, URLs, IPs and domains are extracted offline; untick what you don't want, then add them to the current case.</p>
      <textarea className={`${ui.input} h-40 w-full font-mono`} value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste text here…" />
      <div className="flex items-center gap-2">
        <button className={ui.primary} onClick={extract} disabled={!text.trim()}>Extract</button>
        <button className={ui.btn} onClick={add} disabled={found.length === 0}>Add {found.length - skip.size} to case</button>
        <span className="text-sm text-zinc-400">{msg}</span>
      </div>
      <ul className="space-y-1 text-sm">
        {found.map((f, i) => (
          <li key={`${f.type}:${f.value}`}><label className="flex items-center gap-2">
            <input type="checkbox" checked={!skip.has(i)} onChange={() => toggle(i)} />
            <span className="w-16 text-zinc-500">{f.type}</span><span className="font-mono">{f.value}</span>
          </label></li>
        ))}
      </ul>
    </div>
  );
}

export default definePlugin({ tabs: { BulkImport } });
