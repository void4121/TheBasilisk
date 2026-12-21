// Ctrl+K / Cmd+K: search and run any command (switch case, open a page, find an entity, run a transform...).
import { useEffect, useMemo, useRef, useState } from "react";

/** Dispatch this window event to open the palette (e.g. from the top bar search button). */
export const OPEN_PALETTE = "osint:palette";

export interface Command { id: string; label: string; hint?: string; run: () => void }

export default function CommandPalette({ commands }: { commands: Command[] }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const box = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOpen((o) => !o); setQuery(""); setIndex(0); }
      else if (e.key === "Escape") setOpen(false);
    };
    const show = () => { setOpen(true); setQuery(""); setIndex(0); };
    window.addEventListener("keydown", onKey); window.addEventListener(OPEN_PALETTE, show);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener(OPEN_PALETTE, show); };
  }, []);
  useEffect(() => { if (open) box.current?.focus(); }, [open]);

  const matches = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    return commands.filter((c) => { const t = `${c.label} ${c.hint ?? ""}`.toLowerCase(); return words.every((w) => t.includes(w)); }).slice(0, 50);
  }, [commands, query]);

  if (!open) return null;
  const run = (c: Command | undefined) => { if (c) { setOpen(false); c.run(); } };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setIndex((i) => Math.min(i + 1, matches.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setIndex((i) => Math.max(i - 1, 0)); }
    else if (e.key === "Enter") run(matches[index]);
  };

  return (
    <div role="dialog" className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 pt-24" onClick={() => setOpen(false)}>
      <div className="w-[36rem] overflow-hidden rounded-lg border border-zinc-700 bg-zinc-900 shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <input ref={box} className="w-full border-b border-zinc-800 bg-transparent px-4 py-3 outline-none" placeholder="Type a command, case or entity…"
          value={query} onChange={(e) => { setQuery(e.target.value); setIndex(0); }} onKeyDown={onKey} />
        <ul className="max-h-96 overflow-auto py-1 text-sm">
          {matches.length === 0 && <li className="px-4 py-2 text-zinc-500">No matches</li>}
          {matches.map((c, i) => (
            <li key={c.id}><button className={`flex w-full gap-3 px-4 py-1.5 text-left ${i === index ? "bg-sky-600/30" : "hover:bg-zinc-800"}`}
              onMouseEnter={() => setIndex(i)} onClick={() => run(c)}>
              <span className="flex-1 truncate">{c.label}</span>{c.hint && <span className="text-xs text-zinc-500">{c.hint}</span>}
            </button></li>
          ))}
        </ul>
        <div className="border-t border-zinc-800 px-4 py-1.5 text-xs text-zinc-500">↑↓ to move · Enter to run · Esc to close</div>
      </div>
    </div>
  );
}
