// Tabs above the canvas: one per graph of the case (ADR 0016). Double-click a tab to rename it; × deletes a
// graph (its entities go back to Main); + makes an empty one.
import { useState } from "react";
import { api, CaseGraph } from "../api";
import { Icon } from "../icons";

interface Props {
  caseId: number;
  graphs: CaseGraph[];
  activeId: number | null;
  onPick: (id: number) => void;
  reload: () => void;
  say: (msg: string) => void;
}

export default function GraphTabs({ caseId, graphs, activeId, onPick, reload, say }: Props) {
  const [editing, setEditing] = useState<number | null>(null);
  const fail = (e: unknown) => say(e instanceof Error ? e.message : String(e));
  const rename = (g: CaseGraph, name: string) => {
    setEditing(null);
    if (name.trim() && name.trim() !== g.name) api.renameGraph(caseId, g.id, name.trim()).then(reload).catch(fail);
  };
  const remove = (g: CaseGraph) => {
    if (!confirm(`Delete the graph "${g.name}"?\n\nIts entities are NOT deleted: those that are in no other graph go back to ${graphs[0]?.name ?? "Main"}.`)) return;
    api.deleteGraph(caseId, g.id).then(() => { if (g.id === activeId && graphs[0]) onPick(graphs[0].id); reload(); }).catch(fail);
  };
  const add = () => {
    const name = prompt("Name of the new graph", `Graph ${graphs.length + 1}`);
    if (name?.trim()) api.createGraph(caseId, name.trim()).then((g) => { reload(); onPick(g.id); }).catch(fail);
  };
  if (graphs.length <= 1 && graphs.every((g) => g.main)) {
    return <button className="ml-1 flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-zinc-500 hover:bg-zinc-800 hover:text-zinc-300" onClick={add} title="New graph in this case (or right-click a node → Break out)"><Icon name="plus" size={11} />graph</button>;
  }
  return (
    <div className="flex min-w-0 items-center gap-0.5 overflow-x-auto px-1" role="tablist">
      {graphs.map((g) => {
        const on = g.id === activeId;
        return (
          <div key={g.id} role="tab" aria-selected={on} onClick={() => onPick(g.id)} onDoubleClick={() => setEditing(g.id)} title={`${g.entity_ids.length} entities · double-click to rename`}
            className={`group flex shrink-0 cursor-pointer items-center gap-1.5 rounded-t-md border-b-2 px-2.5 py-1 text-xs ${on ? "border-sky-500 bg-zinc-900 text-zinc-100" : "border-transparent text-zinc-400 hover:bg-zinc-900/60 hover:text-zinc-200"}`}>
            <Icon name={g.main ? "share" : "layers"} size={12} className={on ? "text-sky-400" : "text-zinc-500"} />
            {editing === g.id
              ? <input autoFocus defaultValue={g.name} className="w-28 rounded border border-zinc-600 bg-zinc-950 px-1 text-xs outline-none" onClick={(e) => e.stopPropagation()}
                  onBlur={(e) => rename(g, e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") rename(g, e.currentTarget.value); if (e.key === "Escape") setEditing(null); }} />
              : <span className="max-w-40 truncate">{g.name}</span>}
            <span className="text-[10px] text-zinc-500">{g.entity_ids.length}</span>
            {!g.main && <button className="rounded p-0.5 text-zinc-600 opacity-0 hover:bg-zinc-700 hover:text-zinc-200 group-hover:opacity-100" title="Delete this graph (keeps its entities)"
              onClick={(e) => { e.stopPropagation(); remove(g); }}><Icon name="x" size={11} /></button>}
          </div>
        );
      })}
      <button className="ml-0.5 shrink-0 rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-zinc-200" onClick={add} title="New empty graph"><Icon name="plus" size={13} /></button>
    </div>
  );
}
