// Dropdown / context menu: closes on outside click or Esc.
import { ReactNode, useEffect, useRef } from "react";
import { Icon } from "../icons";

export function useOutside(onClose: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const down = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) onClose(); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("mousedown", down); window.addEventListener("keydown", key);
    return () => { window.removeEventListener("mousedown", down); window.removeEventListener("keydown", key); };
  }, [onClose]);
  return ref;
}

export const menuBox = "z-40 min-w-56 overflow-hidden rounded-lg border border-zinc-700 bg-zinc-900 py-1 text-sm shadow-2xl";

export function MenuItem({ icon, children, onClick, hint, tone = "" }: { icon?: string; children: ReactNode; onClick: () => void; hint?: string; tone?: string }) {
  return (
    <button onClick={onClick} className={`flex w-full items-center gap-2.5 px-3 py-1.5 text-left hover:bg-zinc-800 ${tone || "text-zinc-200"}`}>
      {icon && <Icon name={icon} size={15} className="text-zinc-400" />}<span className="flex-1 truncate">{children}</span>
      {hint && <span className="text-xs text-zinc-500">{hint}</span>}
    </button>
  );
}

export const MenuSep = () => <div className="my-1 border-t border-zinc-800" />;
export const MenuLabel = ({ children }: { children: ReactNode }) => <div className="px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">{children}</div>;
