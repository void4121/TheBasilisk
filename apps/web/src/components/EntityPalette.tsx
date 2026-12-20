// Maltego-style entity palette: quick-add box with type auto-detection, plus a searchable list of
// entity types you can drag onto the graph (or click to use in the quick-add box).
import { useMemo, useRef, useState } from "react";
import { detectType, ENTITY_CATALOG, entityStyle } from "../entityTypes";
import { Icon } from "../icons";
import { input, sectionTitle } from "../ui";

export const DRAG_MIME = "application/x-osint-entity-type";

export default function EntityPalette({ onAdd, disabled }: { onAdd: (type: string, value: string) => Promise<boolean>; disabled: boolean }) {
  const [value, setValue] = useState("");
  const [forced, setForced] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [closed, setClosed] = useState<string[]>([]);
  const box = useRef<HTMLInputElement>(null);

  const type = forced ?? detectType(value);
  const st = entityStyle(type);
  const submit = async () => { if (value.trim() && await onAdd(type, value.trim())) { setValue(""); setForced(null); } };

  const groups = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const hit = ENTITY_CATALOG.filter((t) => words.every((w) => `${t.label} ${t.id} ${t.category}`.toLowerCase().includes(w)));
    return [...new Set(hit.map((t) => t.category))].map((c) => ({ c, items: hit.filter((t) => t.category === c) }));
  }, [q]);

  return (
    <div className="flex h-full flex-col bg-zinc-950/60">
      <div className="space-y-2 border-b border-zinc-800 p-3">
        <div className={sectionTitle}>Quick add</div>
        <input ref={box} className={`${input} w-full`} placeholder="Domain, IP, email, name…" value={value} disabled={disabled}
          onChange={(e) => setValue(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") void submit(); if (e.key === "Escape") setForced(null); }} />
        <div className="flex items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium text-zinc-950" style={{ backgroundColor: st.color }}>
            <Icon name={st.icon} size={12} />{st.label}
          </span>
          {forced ? <button className="text-zinc-500 hover:text-zinc-300" onClick={() => setForced(null)}>auto-detect</button>
            : <span className="text-zinc-600">{value ? "auto" : ""}</span>}
          <button className="ml-auto rounded bg-sky-600 px-2 py-0.5 font-medium text-white hover:bg-sky-500 disabled:opacity-40" disabled={disabled || !value.trim()} onClick={() => void submit()}>Add</button>
        </div>
      </div>
      <div className="flex items-center gap-2 px-3 pb-1 pt-3"><span className={sectionTitle}>Entity palette</span></div>
      <div className="px-3 pb-2">
        <div className="relative">
          <Icon name="search" size={14} className="absolute left-2 top-2.5 text-zinc-500" />
          <input className={`${input} w-full pl-7`} placeholder="Search types…" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto px-2 pb-3">
        {groups.map(({ c, items }) => {
          const isClosed = closed.includes(c) && !q;
          return (
            <div key={c} className="mb-1">
              <button className="flex w-full items-center gap-1 px-1 py-1 text-xs font-medium text-zinc-400 hover:text-zinc-200"
                onClick={() => setClosed(isClosed ? closed.filter((x) => x !== c) : [...closed, c])}>
                <Icon name={isClosed ? "right" : "down"} size={13} />{c}<span className="ml-auto text-zinc-600">{items.length}</span>
              </button>
              {!isClosed && items.map((t) => (
                <div key={t.id} draggable={!disabled} title={`Drag onto the graph, or click to add a ${t.label.toLowerCase()}. e.g. ${t.example}`}
                  onDragStart={(e) => { e.dataTransfer.setData(DRAG_MIME, t.id); e.dataTransfer.effectAllowed = "copy"; }}
                  onClick={() => { setForced(t.id); box.current?.focus(); }}
                  className={`flex cursor-grab items-center gap-2.5 rounded-md px-2 py-1.5 text-sm active:cursor-grabbing ${forced === t.id ? "bg-zinc-800 text-zinc-100" : "text-zinc-300 hover:bg-zinc-800/70"}`}>
                  <span className="flex h-6 w-6 items-center justify-center rounded-full text-zinc-950" style={{ backgroundColor: t.color }}><Icon name={t.icon} size={13} /></span>
                  <span className="truncate">{t.label}</span>
                </div>
              ))}
            </div>
          );
        })}
      </div>
      <p className="border-t border-zinc-800 px-3 py-2 text-[11px] leading-4 text-zinc-600">Drag a type onto the graph to place it there. Right-click a node for transforms.</p>
    </div>
  );
}
