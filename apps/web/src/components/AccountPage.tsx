// Change password / log out.
import { FormEvent, useState } from "react";
import { api } from "../api";
import { Icon } from "../icons";
import { btn, card, input, primary } from "../ui";

export default function AccountPage() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [msg, setMsg] = useState("");

  const change = async (e: FormEvent) => {
    e.preventDefault();
    try { await api.changePassword(current, next); setMsg("Password changed. Other sessions were logged out."); setCurrent(""); setNext(""); }
    catch (err) { setMsg(err instanceof Error ? err.message : String(err)); }
  };
  const logout = async () => { await api.logout().catch(() => undefined); window.location.reload(); };

  return (
    <div className="mx-auto w-full max-w-lg space-y-5 p-6">
      <div><h1 className="text-xl font-semibold">Account & password</h1><p className="text-sm text-zinc-400">Changing the password logs out every other session.</p></div>
      <form onSubmit={change} className={`${card} flex flex-col gap-3`}>
        <h2 className="font-medium">Change password</h2>
        <input className={input} type="password" placeholder="Current password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        <input className={input} type="password" placeholder="New password (10+ characters)" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
        <button className={primary} type="submit" disabled={!current || !next}>Change password</button>
        {msg && <p className="text-sm text-zinc-300">{msg}</p>}
      </form>
      <button className={btn} onClick={logout}><Icon name="logout" size={14} />Log out</button>
    </div>
  );
}
