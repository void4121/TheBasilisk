// Minimal modal dialog (Esc or backdrop click closes it).
import { ReactNode, useEffect } from "react";
import { Icon } from "../icons";
import { iconBtn } from "../ui";

export default function Modal({ title, onClose, children, width = "w-[34rem]" }: { title: string; onClose: () => void; children: ReactNode; width?: string }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);
  return (
    <div role="dialog" className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 pt-20 backdrop-blur-[2px]" onMouseDown={onClose}>
      <div className={`${width} max-w-[95vw] rounded-xl border border-zinc-700 bg-zinc-900 shadow-2xl`} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center border-b border-zinc-800 px-5 py-3">
          <h2 className="font-semibold">{title}</h2>
          <button className={`${iconBtn} ml-auto`} onClick={onClose} aria-label="Close"><Icon name="x" /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}
