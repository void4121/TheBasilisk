// Notes of a case, or of one entity when entityId is given.
import { useCallback, useEffect, useState } from "react";
import { api, Note } from "../api";
import { input, primary } from "../ui";

export default function NotesList({ caseId, entityId = null }: { caseId: number; entityId?: number | null }) {
  const [notes, setNotes] = useState<Note[]>([]);
  const [text, setText] = useState("");
  const load = useCallback(() => { api.notes(caseId, entityId ?? undefined).then(setNotes).catch(() => undefined); }, [caseId, entityId]);
  useEffect(load, [load]);

  const add = async () => { if (!text.trim()) return; await api.addNote(caseId, text, entityId); setText(""); load(); };
  const del = async (id: number) => { if (confirm("Delete this note?")) { await api.deleteNote(caseId, id); load(); } };

  return (
    <div className="space-y-2">
      <textarea className={`${input} h-20 w-full`} placeholder={entityId ? "Note about this entity…" : "Case note…"} value={text} onChange={(e) => setText(e.target.value)} />
      <button className={primary} onClick={add} disabled={!text.trim()}>Add note</button>
      <ul className="space-y-2 text-sm">
        {notes.map((n) => (
          <li key={n.id} className="rounded-md border border-zinc-800 p-2">
            <div className="flex text-xs text-zinc-500"><span>{new Date(n.created_at).toLocaleString()}{!entityId && n.entity_id ? " · on an entity" : ""}</span>
              <button className="ml-auto text-red-400 hover:text-red-300" onClick={() => del(n.id)}>delete</button></div>
            <p className="whitespace-pre-wrap">{n.body}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
