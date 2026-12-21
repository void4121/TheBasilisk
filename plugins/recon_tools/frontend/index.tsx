// Screenshots tab: the gowitness screenshots of the current case. Imports ONLY @osint/plugin-ui.
import { callAction, definePlugin, TabProps, ui, useEffect, useState } from "@osint/plugin-ui";

interface Shot { file: string; url: string; time: string; entity: string; data: string }

function ScreenshotsTab({ pluginId, caseId }: TabProps) {
  const [shots, setShots] = useState<Shot[]>([]);
  const [total, setTotal] = useState(0);
  const [big, setBig] = useState<Shot | null>(null);
  const [msg, setMsg] = useState("Loading…");
  const load = () => callAction<{ screenshots: Shot[]; total: number }>(pluginId, "screenshots", { limit: 120 }, caseId)
    .then((r) => { setShots(r.screenshots); setTotal(r.total); setMsg(r.total ? "" : "No screenshots yet: select domains/hosts/IPs in the graph and run “Screenshot web pages (gowitness)”."); })
    .catch((e: unknown) => setMsg(e instanceof Error ? e.message : String(e)));
  useEffect(() => { void load(); }, [caseId]);
  return (
    <div className={ui.page}>
      <div className="flex items-center gap-3">
        <div className="flex-1"><h1 className="text-xl font-semibold">Screenshots</h1>
          <p className="text-sm text-zinc-400">{total ? `${total} screenshots in this case` : ""}</p></div>
        <button className={ui.btn} onClick={() => void load()}>Refresh</button>
      </div>
      {msg && <p className="text-sm text-zinc-400">{msg}</p>}
      <div className="grid grid-cols-[repeat(auto-fill,minmax(260px,1fr))] gap-3">
        {shots.map((s) => (
          <button key={s.file} onClick={() => setBig(s)} className="overflow-hidden rounded-lg border border-zinc-800 bg-zinc-900 text-left hover:border-zinc-600">
            <img src={s.data} alt={s.url} className="aspect-video w-full object-cover object-top" />
            <div className="truncate px-2 py-1.5 font-mono text-xs text-zinc-300">{s.url}</div>
            <div className="px-2 pb-1.5 text-[11px] text-zinc-500">{s.time}</div>
          </button>
        ))}
      </div>
      {big && (
        <div className="fixed inset-0 z-50 flex flex-col items-center justify-center bg-black/80 p-6" onClick={() => setBig(null)}>
          <div className="mb-2 font-mono text-sm text-zinc-200">{big.url}</div>
          <img src={big.data} alt={big.url} className="max-h-[85vh] max-w-full rounded border border-zinc-700" />
        </div>
      )}
    </div>
  );
}

export default definePlugin({ tabs: { ScreenshotsTab } });
