// Profile → Plugins & API keys: installed plugins, their transforms and tabs, settings, load errors.
import { useState } from "react";
import type { PluginInfo } from "../api";
import { Icon } from "../icons";
import { btn, card, page } from "../ui";
import PluginSettings from "./PluginSettings";

export default function PluginsPage({ plugins }: { plugins: PluginInfo[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const [details, setDetails] = useState<string | null>(null);
  return (
    <div className={page}>
      <div>
        <h1 className="text-xl font-semibold">Plugins & API keys</h1>
        <p className="text-sm text-zinc-400">Each plugin adds transforms (right-click a node) and sometimes a tool page. API keys are stored locally and never shown again.</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {plugins.map((p) => (
          <div key={p.id} className={`${card} flex flex-col`}>
            <div className="flex items-start gap-3">
              <span className={`flex h-9 w-9 items-center justify-center rounded-lg ${p.error ? "bg-red-950 text-red-400" : "bg-zinc-800 text-sky-400"}`}><Icon name={p.error ? "x" : "grid"} size={18} /></span>
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline gap-2"><span className="font-medium">{p.name}</span><span className="text-xs text-zinc-500">v{p.version}</span></div>
                <p className="text-sm text-zinc-400">{p.description}</p>
              </div>
            </div>
            {p.error && <p className="mt-3 rounded-md border border-red-900 bg-red-950/40 p-2 text-sm text-red-300">Failed to load: {p.error}</p>}
            <div className="mt-3 flex flex-wrap gap-1.5 text-xs">
              <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-zinc-300">{p.transforms.length} transform{p.transforms.length === 1 ? "" : "s"}</span>
              {p.tabs.map((t) => <span key={t.id} className="rounded-full bg-zinc-800 px-2 py-0.5 text-zinc-300">page: {t.title}</span>)}
            </div>
            <div className="mt-auto flex gap-2 pt-3">
              {p.transforms.length > 0 && <button className={btn} onClick={() => setDetails(details === p.id ? null : p.id)}>{details === p.id ? "Hide transforms" : "Transforms"}</button>}
              {p.has_settings && !p.error && <button className={btn} onClick={() => setOpen(open === p.id ? null : p.id)}><Icon name="key" size={14} />{open === p.id ? "Hide settings" : "Settings & keys"}</button>}
            </div>
            {details === p.id && (
              <ul className="mt-3 space-y-2 border-t border-zinc-800 pt-3">
                {p.transforms.map((t) => (
                  <li key={t.id} className="text-sm"><span className="text-zinc-200">{t.name}</span>
                    <span className={`ml-2 rounded px-1.5 text-[10px] uppercase ${t.passive ? "bg-emerald-950 text-emerald-400" : "bg-amber-950 text-amber-400"}`}>{t.passive ? "passive" : "active"}</span>
                    <div className="text-xs text-zinc-500">{t.description} <span className="text-zinc-600">({t.input_types.join(", ")} → {t.output_types.join(", ") || "—"})</span></div></li>
                ))}
              </ul>
            )}
            {open === p.id && <div className="mt-3 border-t border-zinc-800 pt-3"><PluginSettings pluginId={p.id} /></div>}
          </div>
        ))}
      </div>
    </div>
  );
}
