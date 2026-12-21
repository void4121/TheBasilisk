// Evidence files of a case or one entity: upload, download, delete. Files are always downloaded, never shown inline.
import { ChangeEvent, FormEvent, useCallback, useEffect, useState } from "react";
import { api, EvidenceItem } from "../api";
import { input } from "../ui";

const size = (b: number) => (b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : b > 1024 ? `${(b / 1024).toFixed(0)} kB` : `${b} B`);

type CaptureMeta = { url?: string; captured_at?: string; status?: number; part?: string; warnings?: string[] };

export default function EvidenceList({ caseId, entityId = null, showCapture = false }: { caseId: number; entityId?: number | null; showCapture?: boolean }) {
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [msg, setMsg] = useState("");
  const load = useCallback(() => { api.evidence(caseId, entityId ?? undefined).then(setItems).catch(() => undefined); }, [caseId, entityId]);
  useEffect(load, [load]);

  const upload = async (e: ChangeEvent<HTMLInputElement>) => {
    const files = [...(e.target.files ?? [])];
    e.target.value = "";
    for (const f of files) {
      setMsg(`Uploading ${f.name}…`);
      try { await api.uploadEvidence(caseId, f, entityId); setMsg(""); } catch (err) { setMsg(err instanceof Error ? err.message : String(err)); }
    }
    load();
  };
  const del = async (id: number) => { if (confirm("Delete this evidence file?")) { await api.deleteEvidence(caseId, id); load(); } };
  const [url, setUrl] = useState("");
  const capture = async (e: FormEvent) => {
    e.preventDefault();
    setMsg("Capturing…");
    try {
      const files = await api.capture(caseId, url.trim(), entityId);
      const warn = (files[files.length - 1]?.meta as CaptureMeta | undefined)?.warnings ?? [];
      setMsg(`Captured ${files.length} file(s)${warn.length ? `. ${warn.join("; ")}` : ""}`); setUrl("");
    } catch (err) { setMsg(err instanceof Error ? err.message : String(err)); }
    load();
  };

  return (
    <div className="space-y-2 text-sm">
      {(showCapture || entityId !== null) && <form onSubmit={capture} className="flex gap-2">
        <input className={`${input} min-w-0 flex-1`} placeholder="https://… capture a web page (HTML + screenshot + hashes)" value={url} onChange={(e) => setUrl(e.target.value)} />
        <button className="rounded-md bg-zinc-800 px-3 py-1.5 hover:bg-zinc-700 disabled:opacity-40" disabled={!/^https?:\/\/./.test(url.trim())}>Capture</button>
      </form>}
      <label className="inline-block cursor-pointer rounded-md bg-zinc-800 px-3 py-1.5 hover:bg-zinc-700">Attach files…<input type="file" multiple className="hidden" onChange={upload} /></label>
      <span className="ml-2 text-zinc-400">{msg}</span>
      <ul className="space-y-1">
        {items.map((ev) => (
          <li key={ev.id} className="flex items-center gap-2">
            <a className="min-w-0 flex-1 truncate text-sky-300 hover:underline" href={api.evidenceUrl(caseId, ev.id)} title={`sha256 ${ev.sha256}`}>{ev.filename}</a>
            {(ev.meta as CaptureMeta)?.url && <span className="truncate text-xs text-zinc-500" title={(ev.meta as CaptureMeta).url}>
              {(ev.meta as CaptureMeta).part} · HTTP {(ev.meta as CaptureMeta).status ?? "?"} · {((ev.meta as CaptureMeta).captured_at ?? "").replace("T", " ").slice(0, 16)} UTC</span>}
            <span className="text-xs text-zinc-500">{size(ev.size)}</span>
            <button className="text-xs text-red-400 hover:text-red-300" onClick={() => del(ev.id)}>delete</button>
          </li>
        ))}
      </ul>
    </div>
  );
}
