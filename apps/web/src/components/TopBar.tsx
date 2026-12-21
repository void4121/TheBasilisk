// Top bar: brand, case switcher, command search, running-job indicator and the profile menu.
import { useEffect, useState } from "react";
import { api, Case } from "../api";
import { Icon } from "../icons";
import { iconBtn } from "../ui";
import { OPEN_PALETTE } from "./CommandPalette";
import { MenuItem, MenuLabel, MenuSep, menuBox, useOutside } from "./Menu";

interface Props {
  cases: Case[];
  current: Case | null;
  onSwitch: (id: number) => void;
  onNewCase: () => void;
  onEditCase: () => void;
  running: number;
  onShowJobs: () => void;
  onOpen: (view: "plugins" | "tools" | "appearance" | "account" | "data") => void;
}

export default function TopBar({ cases, current, onSwitch, onNewCase, onEditCase, running, onShowJobs, onOpen }: Props) {
  const scopeLines = current?.scope.split("\n").filter((s) => s.trim()).length ?? 0;
  return (
    <header className="relative flex h-12 shrink-0 items-center gap-3 border-b border-zinc-800/80 bg-zinc-950/40 px-3 backdrop-blur">
      <div className="accent-bar pointer-events-none absolute inset-x-0 -bottom-px h-px opacity-60" />
      <div className="flex items-center gap-2 pr-2 font-semibold tracking-tight">
        <span className="flex h-7 w-7 items-center justify-center rounded-md bg-gradient-to-br from-sky-500/30 to-sky-700/20 text-sky-300 ring-1 ring-sky-500/30"><Icon name="target" size={17} /></span>
        <span className="hidden sm:inline">OSINT Platform</span>
      </div>
      <CaseSwitcher cases={cases} current={current} onSwitch={onSwitch} onNewCase={onNewCase} onEditCase={onEditCase} />
      {current && (
        <button onClick={onEditCase} title={current.scope || "No scope set: active transforms are not restricted"}
          className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs md:inline-flex ${scopeLines ? "border-emerald-800 bg-emerald-950/50 text-emerald-300" : "border-amber-800 bg-amber-950/40 text-amber-300"}`}>
          <Icon name="shield" size={12} />{scopeLines ? `Scope: ${scopeLines} entr${scopeLines === 1 ? "y" : "ies"}` : "No scope set"}
        </button>
      )}
      <button onClick={() => window.dispatchEvent(new Event(OPEN_PALETTE))}
        className="ml-auto hidden w-72 items-center gap-2 rounded-md border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-sm text-zinc-500 hover:border-zinc-700 lg:flex">
        <Icon name="search" size={14} /><span className="flex-1 truncate text-left">Search or run a command…</span>
        <kbd className="rounded border border-zinc-700 px-1.5 text-[10px] text-zinc-400">Ctrl K</kbd>
      </button>
      <button onClick={onShowJobs} className={`ml-auto flex items-center gap-1.5 rounded-md px-2 py-1 text-xs lg:ml-0 ${running ? "text-sky-300" : "text-zinc-500 hover:text-zinc-300"}`} title="Jobs">
        <Icon name="activity" size={15} className={running ? "animate-pulse" : ""} />{running ? `${running} running` : "Jobs"}
      </button>
      <ProfileMenu onOpen={onOpen} />
    </header>
  );
}

function CaseSwitcher({ cases, current, onSwitch, onNewCase, onEditCase }: Pick<Props, "cases" | "current" | "onSwitch" | "onNewCase" | "onEditCase">) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const ref = useOutside(() => setOpen(false));
  const list = cases.filter((c) => c.name.toLowerCase().includes(q.toLowerCase()));
  const pick = (fn: () => void) => () => { setOpen(false); setQ(""); fn(); };
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen(!open)} className="flex items-center gap-2 rounded-md border border-zinc-800 bg-zinc-900 px-2.5 py-1 text-sm hover:border-zinc-700">
        <Icon name="briefcase" size={15} className="text-zinc-400" />
        <span className="max-w-56 truncate">{current?.name ?? "No case selected"}</span>
        <Icon name="down" size={14} className="text-zinc-500" />
      </button>
      {open && (
        <div className={`${menuBox} absolute left-0 top-full mt-1 w-72`}>
          {cases.length > 6 && <input autoFocus className="mx-2 mb-1 w-[calc(100%-1rem)] rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-sm outline-none" placeholder="Filter cases…" value={q} onChange={(e) => setQ(e.target.value)} />}
          <MenuLabel>Cases</MenuLabel>
          <div className="max-h-72 overflow-auto">
            {list.map((c) => <MenuItem key={c.id} icon={c.id === current?.id ? "right" : "briefcase"} onClick={pick(() => onSwitch(c.id))}>{c.name}</MenuItem>)}
            {list.length === 0 && <p className="px-3 py-1.5 text-zinc-500">No cases</p>}
          </div>
          <MenuSep />
          <MenuItem icon="plus" onClick={pick(onNewCase)}>New case…</MenuItem>
          {current && <MenuItem icon="edit" onClick={pick(onEditCase)}>Case settings & scope…</MenuItem>}
        </div>
      )}
    </div>
  );
}

function ProfileMenu({ onOpen }: { onOpen: Props["onOpen"] }) {
  const [open, setOpen] = useState(false);
  const [user, setUser] = useState<string | null>(null);
  const ref = useOutside(() => setOpen(false));
  useEffect(() => { api.authStatus().then((s) => setUser(s.user?.username ?? null)).catch(() => undefined); }, []);
  const logout = async () => { await api.logout().catch(() => undefined); window.location.reload(); };
  const go = (v: "plugins" | "tools" | "appearance" | "account" | "data") => () => { setOpen(false); onOpen(v); };
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen(!open)} className={`${iconBtn} rounded-full`} title={user ? `Signed in as ${user}` : "Profile"} aria-label="Profile">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-sky-400 to-sky-700 shadow-[0_0_12px_rgb(var(--glow)/0.45)] text-sm font-semibold uppercase text-white">
          {user ? user[0] : <Icon name="user" size={16} />}
        </span>
      </button>
      {open && (
        <div className={`${menuBox} absolute right-0 top-full mt-1`}>
          <div className="border-b border-zinc-800 px-3 py-2">
            <div className="text-xs text-zinc-500">Signed in as</div><div className="font-medium">{user ?? "local user"}</div>
          </div>
          <div className="py-1">
            <MenuItem icon="grid" onClick={go("plugins")}>Plugins & API keys</MenuItem>
            <MenuItem icon="wrench" onClick={go("tools")}>Tools & installs</MenuItem>
            <MenuItem icon="palette" onClick={go("appearance")}>Appearance</MenuItem>
            <MenuItem icon="key" onClick={go("account")}>Account & password</MenuItem>
            <MenuItem icon="save" onClick={go("data")}>Data folder & backup</MenuItem>
          </div>
          <MenuSep />
          <MenuItem icon="logout" onClick={logout} tone="text-red-300">Log out</MenuItem>
        </div>
      )}
    </div>
  );
}
