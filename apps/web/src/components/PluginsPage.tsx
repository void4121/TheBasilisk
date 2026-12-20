// Lists installed plugins, their transforms, tabs and load errors.
import { useState } from "react";
import type { PluginInfo } from "../api";
import { btn, card } from "../ui";
import PluginSettings from "./PluginSettings";

export default function PluginsPage({ plugins }: { plugins: PluginInfo[] }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="space-y-4 overflow-auto p-6">
      <h1 className="text-xl font-semibold">Plugins</h1>
      {plugins.map((p) => (
        <div key={p.id} className={card}>
          <div className="flex items-baseline gap-2"><span className="font-medium">{p.name}</span><span className="text-xs text-zinc-500">v{p.version}</span></div>
          <p className="text-sm text-zinc-400">{p.description}</p>
          {p.error && <p className="mt-2 text-sm text-red-400">Error: {p.error}</p>}
          {p.tabs.length > 0 && <p className="mt-2 text-xs text-zinc-500">Tabs: {p.tabs.map((t) => t.title).join(", ")}</p>}
          <ul className="mt-3 space-y-1.5">
            {p.transforms.map((t) => (
              <li key={t.id} className="text-sm"><span className="font-mono text-sky-300">{t.id}</span>
                <span className={`ml-2 rounded px-1.5 text-xs ${t.passive ? "bg-emerald-900 text-emerald-300" : "bg-amber-900 text-amber-300"}`}>{t.passive ? "passive" : "active"}</span>
                <div className="text-zinc-500">{t.description} ({t.input_types.join(", ")} → {t.output_types.join(", ") || "—"})</div></li>
            ))}
          </ul>
          {p.has_settings && !p.error && <button className={`${btn} mt-3`} onClick={() => setOpen(open === p.id ? null : p.id)}>{open === p.id ? "Hide settings" : "Settings"}</button>}
          {open === p.id && <PluginSettings pluginId={p.id} />}
        </div>
      ))}
    </div>
  );
}
