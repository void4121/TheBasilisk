// Shows first-run setup or login until there is a session, then renders the app (ADR 0005).
import { FormEvent, ReactNode, useCallback, useEffect, useState } from "react";
import { api, AuthStatus, UNAUTHORIZED } from "../api";
import { card, input, primary } from "../ui";

export default function AuthGate({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [error, setError] = useState("");
  const check = useCallback(() => { api.authStatus().then(setStatus).catch((e: unknown) => setError(String(e))); }, []);

  useEffect(() => {
    check();
    window.addEventListener(UNAUTHORIZED, check);
    return () => window.removeEventListener(UNAUTHORIZED, check);
  }, [check]);

  if (error) return <p className="p-6 text-red-400">Cannot reach the API: {error}</p>;
  if (!status) return null;
  if (status.auth_disabled || status.user) return <>{children}</>;
  return <LoginForm setup={status.setup_required} onDone={check} />;
}

function LoginForm({ setup, onDone }: { setup: boolean; onDone: () => void }) {
  const [username, setUsername] = useState(setup ? "admin" : "");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [msg, setMsg] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (setup && password !== repeat) { setMsg("Passwords differ"); return; }
    try { await (setup ? api.setup(username, password) : api.login(username, password)); onDone(); }
    catch (err) { setMsg(err instanceof Error ? err.message : String(err)); }
  };

  return (
    <div className="flex h-full items-center justify-center">
      <form onSubmit={submit} className={`${card} flex w-80 flex-col gap-3`}>
        <h1 className="text-lg font-semibold">{setup ? "Create your account" : "OSINT Platform login"}</h1>
        {setup && <p className="text-sm text-zinc-400">First run: choose a username and a password (10+ characters). Forgot it later? Run <code>make reset-password u=NAME</code>.</p>}
        <input className={input} placeholder="Username" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} />
        <input className={input} type="password" placeholder="Password" autoComplete={setup ? "new-password" : "current-password"} value={password} onChange={(e) => setPassword(e.target.value)} />
        {setup && <input className={input} type="password" placeholder="Repeat password" autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} />}
        <button className={primary} type="submit" disabled={!username || !password}>{setup ? "Create account" : "Log in"}</button>
        {msg && <p className="text-sm text-red-400">{msg}</p>}
      </form>
    </div>
  );
}
