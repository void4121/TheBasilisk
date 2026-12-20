// Create a case or edit its name, description and scope.
import { FormEvent, useState } from "react";
import { api, Case } from "../api";
import { btn, input, primary } from "../ui";
import Modal from "./Modal";

interface Props { existing: Case | null; onClose: () => void; onSaved: (c: Case) => void }

export default function CaseDialog({ existing, onClose, onSaved }: Props) {
  const [name, setName] = useState(existing?.name ?? "");
  const [description, setDescription] = useState(existing?.description ?? "");
  const [scope, setScope] = useState(existing?.scope ?? "");
  const [error, setError] = useState("");

  const save = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const body = { name: name.trim(), description, scope };
      onSaved(existing ? await api.updateCase(existing.id, body) : await api.createCase(body));
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
  };

  return (
    <Modal title={existing ? `Case settings: ${existing.name}` : "New case"} onClose={onClose}>
      <form onSubmit={save} className="flex flex-col gap-3 text-sm">
        <label className="flex flex-col gap-1"><span className="text-zinc-400">Name</span>
          <input autoFocus className={input} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. ACME external pentest" /></label>
        <label className="flex flex-col gap-1"><span className="text-zinc-400">Description</span>
          <input className={input} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Optional" /></label>
        <label className="flex flex-col gap-1"><span className="text-zinc-400">Scope: one domain, IP or CIDR per line</span>
          <textarea className={`${input} h-36 font-mono`} value={scope} onChange={(e) => setScope(e.target.value)} placeholder={"example.com\n203.0.113.0/24"} />
          <span className="text-xs text-zinc-500">Active transforms and scans only run against targets inside this scope. A domain covers its subdomains. Leave empty for no restriction.</span></label>
        {error && <p className="text-red-400">{error}</p>}
        <div className="mt-2 flex justify-end gap-2">
          <button type="button" className={btn} onClick={onClose}>Cancel</button>
          <button type="submit" className={primary} disabled={!name.trim()}>{existing ? "Save" : "Create case"}</button>
        </div>
      </form>
    </Modal>
  );
}
