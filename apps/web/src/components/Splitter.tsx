// Draggable divider between panels, plus a hook that remembers sizes/toggles in localStorage.
import { PointerEvent as ReactPointerEvent, useEffect, useState } from "react";

/** useState that survives reloads (per browser). Only for UI preferences, never for data. */
export function useStored<T>(key: string, initial: T): [T, (v: T) => void] {
  const [value, setValue] = useState<T>(() => {
    try { const raw = localStorage.getItem(`osint.ui.${key}`); return raw === null ? initial : (JSON.parse(raw) as T); } catch { return initial; }
  });
  useEffect(() => { try { localStorage.setItem(`osint.ui.${key}`, JSON.stringify(value)); } catch { /* private mode: ignore */ } }, [key, value]);
  return [value, setValue];
}

interface Props {
  axis: "x" | "y";        // x = vertical bar resizing a width, y = horizontal bar resizing a height
  size: number;
  setSize: (n: number) => void;
  min: number;
  max: number;
  invert?: boolean;       // true when the panel is right of / below the bar
}

export default function Splitter({ axis, size, setSize, min, max, invert = false }: Props) {
  const onDown = (e: ReactPointerEvent) => {
    e.preventDefault();
    const start = axis === "x" ? e.clientX : e.clientY;
    const s0 = size;
    const move = (ev: PointerEvent) => {
      const d = (axis === "x" ? ev.clientX : ev.clientY) - start;
      setSize(Math.round(Math.min(max, Math.max(min, s0 + (invert ? -d : d)))));
    };
    const up = () => {
      window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up);
      document.body.style.cursor = ""; document.body.style.userSelect = "";
    };
    document.body.style.cursor = axis === "x" ? "col-resize" : "row-resize";
    document.body.style.userSelect = "none";
    window.addEventListener("pointermove", move); window.addEventListener("pointerup", up);
  };
  const cls = axis === "x" ? "w-1.5 -mx-0.5 cursor-col-resize" : "h-1.5 -my-0.5 cursor-row-resize";
  return <div role="separator" aria-orientation={axis === "x" ? "vertical" : "horizontal"} onPointerDown={onDown}
    onDoubleClick={() => setSize(Math.round((min + max) / 2))} title="Drag to resize"
    className={`${cls} z-10 shrink-0 bg-transparent transition-colors hover:bg-sky-500/60 active:bg-sky-500`} />;
}
