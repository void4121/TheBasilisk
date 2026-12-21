// Profile → Tools & installs: every program the plugins use, installed or not, with one-click installs
// (Kali's own password prompt via pkexec, or pipx) and a copy-paste command as the alternative.
import { useCallback, useEffect, useState } from "react";
import { api, ToolInfo, ToolInstall } from "../api";
import { Icon } from "../icons";
import { btn, card, page, primary } from "../ui";

export default function ToolsPage() {
  const [tools, setTools] = useState<ToolInfo[] | null>(null);
  const [inst, setInst] = useState<ToolInstall | null>(null);
  const [err, setErr] = useState("");
  const [copied, setCopied] = useState("");
  const load = useCallback(() => api.tools().then((r) => { setTools(r.tools); if (r.running) setInst(r.running); }).catch((e) => setErr(String(e))), []);
  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!inst || inst.status !== "running") return;
    const t = setInterval(() => api.toolInstall(inst.id).then((i) => { setInst(i); if (i.status !== "running") void load(); }).catch(() => undefined), 1000);
    return () => clearInterval(t);
  }, [inst, load]);

  const install = async (t: ToolInfo, method: string) => {
    setErr("");
    try { setInst(await api.installTool(t.plugin_id, t.bin, method)); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };
  const copy = (cmd: string) => { void navigator.clipboard?.writeText(cmd); setCopied(cmd); setTimeout(() => setCopied(""), 1500); };
  const missing = (tools ?? []).filter((t) => !t.path);
  const groups = Object.entries((tools ?? []).reduce<Record<string, ToolInfo[]>>((a, t) => ({ ...a, [t.plugin]: [...(a[t.plugin] ?? []), t] }), {}));
  const busy = inst?.status === "running";

  return (
    <div className={page}>
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="text-xl font-semibold">Tools & installs</h1>
          <p className="text-sm text-zinc-400">Programs the plugins run. <b>Install</b> uses Kali's own password window (the app never sees your password); pipx installs need no password. Programs are found on your PATH and in <code>~/.local/bin</code> and <code>~/go/bin</code>.</p>
        </div>
        <button className={btn} onClick={() => void load()}><Icon name="activity" size={14} />Re-check</button>
      </div>
      {tools && <div className="flex gap-3 text-sm">
        <span className="rounded-md bg-emerald-950/60 px-2.5 py-1 text-emerald-300">{tools.length - missing.length} installed</span>
        <span className={`rounded-md px-2.5 py-1 ${missing.length ? "bg-amber-950/60 text-amber-300" : "bg-zinc-800 text-zinc-400"}`}>{missing.length} missing</span>
      </div>}
      {err && <div className="rounded-md border border-red-900 bg-red-950/40 p-3 text-sm text-red-200">{err}</div>}
      {inst && (
        <section className={card}>
          <div className="mb-2 flex items-center gap-2 text-sm">
            <span className={inst.status === "done" ? "text-emerald-300" : inst.status === "failed" ? "text-red-300" : "text-sky-300"}>
              {inst.status === "running" ? "Installing" : inst.status === "done" ? "Installed" : "Install failed"}: {inst.bin} ({inst.method} {inst.package})</span>
            {inst.status !== "running" && <button className="ml-auto text-xs text-zinc-500 hover:text-zinc-300" onClick={() => setInst(null)}>dismiss</button>}
          </div>
          <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded bg-zinc-950 p-2 font-mono text-xs text-zinc-300">{inst.log.join("\n")}</pre>
        </section>
      )}
      {tools === null ? <p className="text-sm text-zinc-500">Checking…</p> : groups.map(([plugin, list]) => (
        <section key={plugin} className={card}>
          <h2 className="mb-3 font-medium">{plugin}</h2>
          <div className="divide-y divide-zinc-800">
            {list.map((t) => (
              <div key={t.bin} className="flex flex-wrap items-center gap-3 py-2.5">
                <span className={`flex h-7 w-7 items-center justify-center rounded-full ${t.path ? "bg-emerald-950 text-emerald-300" : "bg-zinc-800 text-zinc-500"}`}>
                  <Icon name={t.path ? "check" : "download"} size={14} /></span>
                <div className="min-w-0 flex-1">
                  <div className="font-mono text-sm">{t.bin}<span className="ml-2 font-sans text-xs text-zinc-500">{t.purpose}</span></div>
                  <div className="truncate text-xs text-zinc-500">{t.path ? `${t.path}${t.version ? ` · ${t.version}` : ""}` : "not installed"}</div>
                  {!t.path && t.manual && <div className="mt-1.5 flex items-start gap-2 rounded-md bg-zinc-950 p-2 text-xs leading-5 text-zinc-300">
                    <span className="flex-1 select-text">{t.manual}</span>
                    {t.manual.includes("run: ") && <button className="shrink-0 text-zinc-500 hover:text-zinc-200" title="Copy the command"
                      onClick={() => copy(t.manual.replace(/^.*?run: /, "").replace(/ - then .*$/, ""))}><Icon name={copied && t.manual.includes(copied) ? "check" : "copy"} size={13} /></button>}
                  </div>}
                </div>
                {!t.path && t.methods.map((m) => (
                  <div key={m.method} className="flex items-center gap-1">
                    <button className={m.method === "apt" ? primary : btn} disabled={busy} onClick={() => void install(t, m.method)}>
                      <Icon name="download" size={14} />{m.method === "apt" ? "Install" : "Install with pipx"}</button>
                    <button className={btn} onClick={() => copy(m.command)} title={m.command}><Icon name={copied === m.command ? "check" : "copy"} size={14} /></button>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
