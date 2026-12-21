// Left navigation, grouped into sections; collapses to an icon rail.
import { Icon } from "../icons";

export interface NavItem { view: string; label: string; icon: string; badge?: string }
export interface NavGroup { title: string; items: NavItem[] }

interface Props { groups: NavGroup[]; view: string; onView: (v: string) => void; collapsed: boolean; onToggle: () => void }

export default function Sidebar({ groups, view, onView, collapsed, onToggle }: Props) {
  return (
    <nav className={`flex shrink-0 flex-col border-r border-zinc-800/80 bg-zinc-950/50 ${collapsed ? "w-14" : "w-56"} transition-[width] duration-150`}>
      <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-2 py-3">
        {groups.filter((g) => g.items.length > 0).map((g) => (
          <div key={g.title} className="mb-4">
            {collapsed ? <div className="mx-2 mb-2 border-t border-zinc-800" /> :
              <div className="mb-1 px-2.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">{g.title}</div>}
            {g.items.map((it) => {
              const on = view === it.view;
              return (
                <button key={it.view} onClick={() => onView(it.view)} title={collapsed ? it.label : undefined}
                  className={`group relative mb-0.5 flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-sm ${on ? "bg-gradient-to-r from-sky-500/20 to-sky-500/5 text-sky-200" : "text-zinc-400 hover:bg-zinc-800/70 hover:text-zinc-100"}`}>
                  {on && <span className="absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-sky-400 shadow-[0_0_8px_rgb(var(--glow)/0.8)]" />}
                  <Icon name={it.icon} size={17} className={on ? "text-sky-400" : "text-zinc-500 group-hover:text-zinc-300"} />
                  {!collapsed && <span className="flex-1 truncate text-left">{it.label}</span>}
                  {!collapsed && it.badge && <span className="rounded-full bg-zinc-800 px-1.5 text-[10px] text-zinc-400">{it.badge}</span>}
                </button>
              );
            })}
          </div>
        ))}
      </div>
      <button onClick={onToggle} className="flex items-center gap-2 border-t border-zinc-800 px-4 py-2.5 text-xs text-zinc-500 hover:text-zinc-300" title={collapsed ? "Expand menu" : "Collapse menu"}>
        <Icon name={collapsed ? "right" : "left"} size={14} />{!collapsed && <span>Collapse</span>}
        {!collapsed && <span className="ml-auto">v0.3</span>}
      </button>
    </nav>
  );
}
