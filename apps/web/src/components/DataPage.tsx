// Profile → Data folder & backup (ADR 0016): where cases, account, API keys and recon-ng modules live, the
// plain-text case folder, and a backup download.
import { useEffect, useState } from "react";
import { api, DataInfo } from "../api";
import { Icon } from "../icons";
import { btn, card, page } from "../ui";

const size = (b: number) => b < 1024 ? `${b} B` : b < 1 << 20 ? `${(b / 1024).toFixed(1)} KB` : b < 1 << 30 ? `${(b / (1 << 20)).toFixed(1)} MB` : `${(b / (1 << 30)).toFixed(2)} GB`;
const WHAT: Record<string, string> = {
  "osint.db": "cases, entities, graphs, notes, jobs, your account, plugin settings",
  "secrets.json": "API keys and passwords (e.g. OpenVAS)",
  "plugins/": "plugin files: recon-ng home with installed modules, scan output",
  "evidence/": "evidence files you uploaded",
  "cases/": "plain-text copy of every case",
};

function Path({ label, value }: { label: string; value: string }) {
  const [ok, setOk] = useState(false);
  return (
    <div>
      <div className="text-xs text-zinc-500">{label}</div>
      <div className="mt-0.5 flex items-center gap-2">
        <code className="min-w-0 flex-1 break-all rounded bg-zinc-950 px-2 py-1 text-sm text-zinc-200">{value}</code>
        <button className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" title="Copy path"
          onClick={() => void navigator.clipboard?.writeText(value).then(() => { setOk(true); setTimeout(() => setOk(false), 1200); })}><Icon name={ok ? "check" : "copy"} size={14} /></button>
      </div>
    </div>
  );
}

export default function DataPage({ say }: { say: (m: string) => void }) {
  const [info, setInfo] = useState<DataInfo | null>(null);
  const load = () => api.dataInfo().then(setInfo).catch((e: unknown) => say(e instanceof Error ? e.message : String(e)));
  useEffect(() => { void load(); }, []);
  const [busy, setBusy] = useState(false);
  const restore = async (f: File) => {
    if (!confirm(`Restore "${f.name}" at the next start? Everything in the data folder will be replaced by the backup (the current folder is kept as a copy).`)) return;
    setBusy(true);
    try { const r = await api.stageRestore(f); say(r.message); void load(); } catch (e) { say(e instanceof Error ? e.message : String(e)); }
    setBusy(false);
  };
  const rewrite = () => api.writeCaseFiles().then((r) => { say(`Wrote ${r.written} case folders`); void load(); }).catch((e: unknown) => say(String(e)));
  if (!info) return <div className="p-6 text-sm text-zinc-500">Loading…</div>;
  const total = info.usage.reduce((a, u) => a + u.bytes, 0);
  return (
    <div className={`${page} max-w-3xl`}>
      <div><h1 className="text-xl font-semibold">Data folder & backup</h1>
        <p className="text-sm text-zinc-400">Everything that belongs to this installation lives in one folder <b>outside the code</b>, so installing a new
          version of the platform keeps your cases, account, API keys and recon-ng modules.</p></div>

      <section className={`${card} space-y-3`}>
        <Path label={`Data folder${info.custom ? " (set by OSINT_DATA_DIR)" : ""}`} value={info.data_dir} />
        <table className="w-full text-sm"><tbody>
          {info.usage.map((u) => <tr key={u.name} className="border-t border-zinc-800">
            <td className="py-1.5 pr-3 font-mono text-zinc-200">{u.name}</td><td className="py-1.5 pr-3 text-zinc-400">{WHAT[u.name] ?? ""}</td>
            <td className="py-1.5 text-right tabular-nums text-zinc-400">{size(u.bytes)}</td></tr>)}
          <tr className="border-t border-zinc-700"><td className="py-1.5 font-medium" colSpan={2}>Total</td><td className="py-1.5 text-right tabular-nums">{size(total)}</td></tr>
        </tbody></table>
      </section>

      <section className={`${card} space-y-3`}>
        <h2 className="font-medium">Cases as plain text</h2>
        <p className="text-sm text-zinc-400">Every case has its own folder with <code>case.txt</code> (everything, readable in any editor),
          <code> entities.csv</code>, <code>links.csv</code> and <code>report.md</code>. They are rewritten a few seconds after each change.</p>
        <Path label="Case folders" value={info.cases_dir} />
        <Path label="Evidence files" value={info.evidence_dir} />
        <button className={btn} onClick={() => void rewrite()}><Icon name="file" size={14} />Rewrite all case files now</button>
      </section>

      <section className={`${card} space-y-3`}>
        <h2 className="font-medium">Backup</h2>
        <p className="text-sm text-zinc-400">A zip of the whole data folder: cases, account, plugin settings, recon-ng modules, evidence.
          For safety the browser download <b>leaves out API keys and passwords</b>. For a complete backup (keys included) run in the project folder:</p>
        <code className="block rounded bg-zinc-950 px-2 py-1.5 text-sm text-zinc-200">make backup</code>
        <p className="text-sm text-zinc-400">Restore with <code>make restore f=path/to/backup.zip</code> while the platform is stopped (the current folder is kept next to it).</p>
        <a className={btn} href={api.backupUrl} download><Icon name="download" size={14} />Download backup (without keys)</a>
      </section>

      <section className={`${card} space-y-3`}>
        <h2 className="font-medium">Restore a backup</h2>
        <p className="text-sm text-zinc-400">Pick a backup zip. It is checked now and restored the <b>next time the platform starts</b>.
          Your current data folder is kept next to it (<code>…before-restore-&lt;time&gt;</code>), and if the backup has no API keys your current keys are kept.</p>
        {info.restore_pending
          ? <div className="flex items-center gap-3 rounded-md border border-amber-800 bg-amber-950/40 px-3 py-2 text-sm text-amber-200">
              <span className="flex-1">A backup is waiting. Restart the platform (Ctrl+C, then <code>make run</code>) to restore it.</span>
              <button className={btn} onClick={() => api.cancelRestore().then(() => { say("Restore cancelled"); void load(); }).catch((e: unknown) => say(String(e)))}>Cancel</button></div>
          : <label className={`${btn} cursor-pointer`}><Icon name="upload" size={14} />{busy ? "Uploading…" : "Choose backup zip…"}
              <input type="file" accept=".zip,application/zip" className="hidden" disabled={busy} onChange={(e) => { const f = e.target.files?.[0]; if (f) void restore(f); e.target.value = ""; }} /></label>}
      </section>
    </div>
  );
}
