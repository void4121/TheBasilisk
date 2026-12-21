// Search launcher panel: grouped links that open in the browser (the app never visits them itself).
import { useState } from "react";
import { Icon } from "../../icons";
import { LaunchGroup } from "../../searchLinks";
import { sectionTitle } from "../../ui";

export default function Launcher({ groups, opened, onOpen }: { groups: LaunchGroup[]; opened?: Set<string>; onOpen?: (url: string) => void }) {
  const [copied, setCopied] = useState("");
  return (
    <div className="space-y-3">
      {groups.map((grp) => (
        <div key={grp.title}>
          <div className={`${sectionTitle} mb-1`}>{grp.title}</div>
          <div className="flex flex-col">
            {grp.items.map((it) => (
              <a key={it.label + it.url} href={it.url} target="_blank" rel="noreferrer noopener" title={it.note ?? it.url}
                onClick={() => { if (it.copy) { void navigator.clipboard?.writeText(it.copy); setCopied(it.url); } onOpen?.(it.url); }}
                className="group flex items-center gap-2 rounded px-1.5 py-1 text-sm text-zinc-300 hover:bg-zinc-800 hover:text-zinc-100">
                <Icon name={opened?.has(it.url) ? "check" : "link"} size={13} className={opened?.has(it.url) ? "text-emerald-400" : "text-zinc-500 group-hover:text-sky-400"} />
                <span className="flex-1 truncate">{it.label}</span>
                {it.copy && <span className="text-[11px] text-zinc-500">{copied === it.url ? "copied" : "copies the name"}</span>}
                {it.note && !it.copy && <span className="max-w-[45%] truncate text-[11px] text-zinc-600">{it.note}</span>}
              </a>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
