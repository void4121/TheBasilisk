// Cytoscape lives ONLY in this file so the renderer can be swapped (e.g. Sigma.js) without touching the app.
import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import cytoscape, { Core, LayoutOptions } from "cytoscape";
import type { Edge, Node } from "../api";
import { entityStyle } from "../entityTypes";
import { iconDataUri } from "../icons";
import { treeLayout } from "./treeLayout";
import { cssVar, THEME_EVENT } from "../theme";

/** Colour the canvas from the active theme (index.css variables); called at start and on every theme change. */
function applyThemeColors(c: Core): void {
  const n = (k: number) => cssVar(`--n-${k}`) || "#71717a", a400 = cssVar("--a-400") || "#38bdf8";
  c.style()
    .selector("node").style({ "border-color": n(900), color: n(300), "text-background-color": n(950) })
    .selector("node:selected").style({ "border-color": n(100), "overlay-color": a400 })
    .selector("node.subject").style({ width: 50, height: 50, "border-width": 5, "border-style": "double", "border-color": "#facc15", "font-weight": "bold" })
    .selector("edge").style({ "line-color": n(600), "target-arrow-color": n(600), color: n(400), "text-background-color": n(950) })
    // the analyst's rating of a link (ADR 0018): confirmed / likely solid, possible dashed, ruled out dotted and faint
    .selector("edge.conf-confirmed").style({ "line-color": "#22c55e", "target-arrow-color": "#22c55e", width: 2.4 })
    .selector("edge.conf-likely").style({ "line-color": "#38bdf8", "target-arrow-color": "#38bdf8", width: 1.9 })
    .selector("edge.conf-possible").style({ "line-color": "#f59e0b", "target-arrow-color": "#f59e0b", "line-style": "dashed" })
    .selector("edge.conf-ruled_out").style({ "line-color": "#ef4444", "target-arrow-color": "#ef4444", "line-style": "dotted", opacity: 0.35 })
    .selector("node.subject:selected").style({ "border-color": n(100) })
    .selector("edge:selected").style({ "line-color": a400, "target-arrow-color": a400 })
    .selector("edge.hl").style({ "line-color": "#facc15", "target-arrow-color": "#facc15" })
    .update();
}

const CONF_CLASSES = "conf-confirmed conf-likely conf-possible conf-ruled_out";

export type LayoutName = "tree-lr" | "tree-tb" | "organic" | "circle" | "concentric" | "grid";
export type EdgeStyle = "auto" | "straight" | "orthogonal" | "curved";
/** select: a drag on empty canvas draws a selection box; pan: it moves the view. Middle mouse / Space always pan. */
export type DragMode = "select" | "pan";
export const LAYOUTS: [LayoutName, string][] = [
  ["tree-lr", "Tree →"], ["tree-tb", "Tree ↓"], ["organic", "Organic"],
  ["circle", "Circular"], ["concentric", "Concentric"], ["grid", "Block"],
];
export const EDGE_STYLES: [EdgeStyle, string][] = [["auto", "Auto"], ["straight", "Straight"], ["orthogonal", "Orthogonal"], ["curved", "Curved"]];

export interface Viewport { positions: Record<string, { x: number; y: number }>; zoom: number; pan: { x: number; y: number } }

/** Imperative operations the app may call on the graph (keeps cytoscape out of other files). */
export interface GraphHandle {
  viewport: () => Viewport;
  restore: (v: Partial<Viewport>) => void;
  focus: (id: number) => void;
  fit: () => void;
  relayout: () => void;
  zoomBy: (factor: number) => void;
  /** Model coordinates of a point on screen (for drag-and-drop from the palette). */
  toModel: (clientX: number, clientY: number) => { x: number; y: number } | null;
  /** Place a node that is about to appear at this model position instead of re-running the layout. */
  pin: (id: number, pos: { x: number; y: number }) => void;
  selectType: (type: string) => void;
  selectAll: () => void;
  zoomToSelection: () => void;
}

interface Props {
  nodes: Node[];
  edges: Edge[];
  selected: number[];
  onSelect: (ids: number[]) => void;
  onContext?: (id: number, clientX: number, clientY: number) => void;
  /** Double-click on a node (rename it). */
  onEdit?: (id: number) => void;
  hiddenTypes?: string[];
  highlight?: { nodes: number[]; edges: number[] } | null;
  layout: LayoutName;
  edgeStyle: EdgeStyle;
  edgeLabels: boolean;
  mode: DragMode;
  /** Keyboard: Delete/Backspace on the canvas. */
  onDeleteKey?: () => void;
  /** Keyboard: V / H switch the drag mode. */
  onModeKey?: (m: DragMode) => void;
}

/** True while the user types somewhere, so graph shortcuts must not fire. */
const typing = () => {
  const a = document.activeElement as HTMLElement | null;
  return !!a && (a.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(a.tagName));
};

const MAX_FIT_ZOOM = 1.15; // a single node must not fill the screen

const MIN_AUTO_ZOOM = 0.75;  // after a layout, zoom out no further than this (labels stay readable); "Fit" shows everything

function layoutOptions(c: Core, name: LayoutName): { opts: LayoutOptions; anchor: { x: number; y: number } | null } {
  const common = { animate: false, fit: false, padding: 50 } as const;
  if (name === "tree-lr" || name === "tree-tb") {
    const vis = c.nodes(":visible");
    const edges = c.edges(":visible").map((e) => [e.source().id(), e.target().id()] as [string, string]);
    const { positions, anchor } = treeLayout({ ids: vis.map((n) => n.id()), edges, label: (id) => String(c.getElementById(id).data("label") ?? "") },
      name === "tree-lr" ? "lr" : "tb");
    return { opts: { ...common, name: "preset", positions: (n: { id: () => string }) => positions.get(n.id()) ?? { x: 0, y: 0 } } as LayoutOptions, anchor };
  }
  return { opts: otherLayout(name, common), anchor: null };
}

function otherLayout(name: LayoutName, common: { animate: false; fit: false; padding: number }): LayoutOptions {
  if (name === "circle") return { ...common, name: "circle", avoidOverlap: true, spacingFactor: 0.9 } as LayoutOptions;
  if (name === "concentric") return { ...common, name: "concentric", minNodeSpacing: 24, concentric: (n: { degree: () => number }) => n.degree(), levelWidth: () => 2 } as LayoutOptions;
  if (name === "grid") return { ...common, name: "grid", avoidOverlap: true, condense: true, sort: (a: { data: (k: string) => string }, b: { data: (k: string) => string }) => a.data("type").localeCompare(b.data("type")) } as LayoutOptions;
  return { ...common, name: "cose", idealEdgeLength: () => 90, nodeRepulsion: () => 12000, nodeOverlap: 20, gravity: 0.6, numIter: 1500, randomize: true } as LayoutOptions;
}

type Curve = "straight" | "round-taxi" | "bezier";
type TaxiDir = "auto" | "downward" | "rightward";

function curve(layout: LayoutName, style: EdgeStyle): { curve: Curve; dir: TaxiDir } {
  const s = style === "auto" ? (layout.startsWith("tree") ? "orthogonal" : "straight") : style;
  if (s === "orthogonal") return { curve: "round-taxi", dir: layout === "tree-tb" ? "downward" : layout === "tree-lr" ? "rightward" : "auto" };
  return { curve: s === "curved" ? "bezier" : "straight", dir: "auto" };
}

const GraphView = forwardRef<GraphHandle, Props>(function GraphView(
  { nodes, edges, selected, onSelect, onContext, onEdit, hiddenTypes = [], highlight = null, layout, edgeStyle, edgeLabels, mode, onDeleteKey, onModeKey }, ref) {
  const el = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const pins = useRef(new Map<string, { x: number; y: number }>());
  const layoutRef = useRef(layout);
  layoutRef.current = layout;
  const select = useRef(onSelect);
  select.current = onSelect;
  const context = useRef(onContext);
  context.current = onContext;
  const edit = useRef(onEdit);
  edit.current = onEdit;
  const keys = useRef({ onDeleteKey, onModeKey, mode });
  keys.current = { onDeleteKey, onModeKey, mode };

  const fitClamped = (anchor: { x: number; y: number } | null = null, minZoom = 0) => {
    const c = cy.current!;
    const visible = c.elements(":visible");
    if (visible.empty()) return;
    c.fit(visible, 50);
    if (c.zoom() > MAX_FIT_ZOOM) { c.zoom(MAX_FIT_ZOOM); c.center(visible); }
    if (c.zoom() < minZoom) {
      // too big to fit readably: zoom to a readable level, showing the root (anchor) or the top-left corner
      const bb = visible.boundingBox({});
      c.zoom(minZoom);
      if (!anchor) c.pan({ x: 60 - bb.x1 * minZoom, y: 50 - bb.y1 * minZoom });
      else if (layoutRef.current === "tree-tb") c.pan({ x: c.width() / 2 - anchor.x * minZoom, y: 60 - anchor.y * minZoom });
      else c.pan({ x: 60 - anchor.x * minZoom, y: c.height() / 2 - anchor.y * minZoom });
    }
  };
  const runLayout = () => {
    const c = cy.current!;
    c.nodes().removeClass("lr");
    if (layoutRef.current === "tree-lr") c.nodes().addClass("lr");
    const { opts, anchor } = layoutOptions(c, layoutRef.current);
    c.elements(":visible").layout(opts).run();
    fitClamped(anchor, MIN_AUTO_ZOOM);
  };

  useEffect(() => {
    const c = cytoscape({
      container: el.current, userZoomingEnabled: false, minZoom: 0.05, maxZoom: 4, boxSelectionEnabled: true, selectionType: "additive",
      style: [
        { selector: "node", style: {
          width: 36, height: 36, "background-color": "data(color)", "background-image": "data(icon)", "background-width": "58%", "background-height": "58%",
          "border-width": 2, "border-color": "#18181b", label: "data(label)", color: "#d4d4d8", "font-size": 11, "font-family": "ui-sans-serif, system-ui",
          "text-valign": "bottom", "text-margin-y": 5, "text-max-width": "160px", "text-wrap": "ellipsis",
          "text-background-color": "#0b0b0e", "text-background-opacity": 0.75, "text-background-padding": "2px", "text-background-shape": "roundrectangle",
          "min-zoomed-font-size": 7 } },
        { selector: "node.lr", style: { "text-valign": "center", "text-halign": "right", "text-margin-x": 6, "text-margin-y": 0 } },
        { selector: "node:selected", style: { "border-width": 3, "border-color": "#f4f4f5", "overlay-color": "#38bdf8", "overlay-opacity": 0.12, "overlay-padding": 6 } },
        { selector: "edge", style: {
          width: 1.4, "line-color": "#52525b", "target-arrow-color": "#52525b", "target-arrow-shape": "triangle", "arrow-scale": 0.8,
          "curve-style": "straight", "taxi-turn": "45%", "taxi-turn-min-distance": 12, "font-size": 9, color: "#a1a1aa",
          "text-background-color": "#0b0b0e", "text-background-opacity": 0.8, "text-background-padding": "1px", "text-rotation": "autorotate" } },
        { selector: "edge.labelled, edge:selected", style: { label: "data(type)" } },
        { selector: "edge:selected", style: { "line-color": "#38bdf8", "target-arrow-color": "#38bdf8", width: 2 } },
        { selector: ".faded", style: { opacity: 0.12 } },
        { selector: "edge.hl", style: { width: 3.5, "line-color": "#facc15", "target-arrow-color": "#facc15" } },
        { selector: "node.hl", style: { "border-width": 4, "border-color": "#facc15" } },
      ],
    });
    c.on("select unselect", () => select.current(c.$("node:selected").map((n) => Number(n.id()))));
    c.on("cxttap", "node", (e) => {
      const n = e.target;
      if (!n.selected()) { c.$(":selected").unselect(); n.select(); }
      const p = (e.originalEvent as MouseEvent | undefined);
      if (p) context.current?.(Number(n.id()), p.clientX, p.clientY);
    });
    c.on("dbltap", "node", (e) => edit.current?.(Number(e.target.id())));
    cy.current = c;
    applyThemeColors(c);
    const recolor = () => applyThemeColors(c);
    window.addEventListener(THEME_EVENT, recolor);
    const ro = new ResizeObserver(() => c.resize()); // panels are resizable: keep the canvas in sync
    if (el.current) ro.observe(el.current);

    // Middle mouse button drag always pans (cytoscape has no built-in for it).
    const box = el.current!;
    let last: { x: number; y: number } | null = null;
    const down = (e: MouseEvent) => { if (e.button === 1) { e.preventDefault(); last = { x: e.clientX, y: e.clientY }; } };
    const move = (e: MouseEvent) => { if (last) { c.panBy({ x: e.clientX - last.x, y: e.clientY - last.y }); last = { x: e.clientX, y: e.clientY }; } };
    const up = (e: MouseEvent) => { if (e.button === 1) last = null; };
    box.addEventListener("mousedown", down);

    // Own wheel zoom (towards the pointer, same speed in Select and Pan mode). Cytoscape's built-in one only
    // works while panning is enabled and damps the first notches heavily while it "detects" the device.
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const px = e.deltaMode === 1 ? e.deltaY * 33 : e.deltaMode === 2 ? e.deltaY * 400 : e.deltaY;
      const step = Math.max(-300, Math.min(300, px));          // one mouse notch ~100 px = ~22 %
      const r = box.getBoundingClientRect();
      c.zoom({ level: c.zoom() * Math.pow(1.002, -step), renderedPosition: { x: e.clientX - r.left, y: e.clientY - r.top } });
    };
    box.addEventListener("wheel", wheel, { passive: false });
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);

    // Keyboard: Space held = pan, Delete = delete selection, Ctrl+A = select all, Esc = clear, V/H = mode, 0 = fit.
    const keydown = (e: KeyboardEvent) => {
      if (typing() || document.querySelector("[role=dialog]")) return;
      if (e.code === "Space") { e.preventDefault(); c.userPanningEnabled(true); return; }
      if (e.key === "Delete" || e.key === "Backspace") { if (c.$("node:selected").nonempty()) { e.preventDefault(); keys.current.onDeleteKey?.(); } return; }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a") { e.preventDefault(); c.nodes(":visible").select(); return; }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "Escape") c.$(":selected").unselect();
      else if (e.key.toLowerCase() === "v") keys.current.onModeKey?.("select");
      else if (e.key.toLowerCase() === "h") keys.current.onModeKey?.("pan");
      else if (e.key === "0") fitClamped();
      else if (e.key === "+" || e.key === "=") c.zoom({ level: c.zoom() * 1.25, renderedPosition: { x: c.width() / 2, y: c.height() / 2 } });
      else if (e.key === "-") c.zoom({ level: c.zoom() / 1.25, renderedPosition: { x: c.width() / 2, y: c.height() / 2 } });
    };
    const keyup = (e: KeyboardEvent) => { if (e.code === "Space") c.userPanningEnabled(keys.current.mode === "pan"); };
    window.addEventListener("keydown", keydown);
    window.addEventListener("keyup", keyup);
    return () => {
      ro.disconnect(); box.removeEventListener("mousedown", down); box.removeEventListener("wheel", wheel); window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up);
      window.removeEventListener("keydown", keydown); window.removeEventListener("keyup", keyup);
      window.removeEventListener(THEME_EVENT, recolor); c.destroy();
    };
  }, []);

  useEffect(() => {
    const c = cy.current!;
    const known = new Set(c.nodes().map((n) => n.id()));
    const added: string[] = [];
    c.batch(() => {
      const ids = new Set(nodes.map((n) => String(n.id)));
      c.nodes().filter((n) => !ids.has(n.id())).remove();
      nodes.forEach((n) => {
        const id = String(n.id);
        const st = entityStyle(n.type);
        const data = { id, type: n.type, label: n.label || n.value, color: st.color, icon: iconDataUri(st.icon) };
        const cls = n.subject ? "subject" : "";
        if (known.has(id)) { c.getElementById(id).data(data).toggleClass("subject", !!n.subject); return; }
        added.push(id);
        c.add({ data, classes: cls, position: pins.current.get(id) ?? { x: 0, y: 0 } });
      });
      const eids = new Set(edges.map((e) => `e${e.id}`));
      c.edges().filter((e) => !eids.has(e.id())).remove();
      edges.forEach((e) => {
        const cls = e.confidence ? `conf-${e.confidence}` : "";
        const label = e.type + (e.confidence ? ` (${e.confidence.replace("_", " ")})` : "");
        const el = c.getElementById(`e${e.id}`);
        if (el.empty()) c.add({ data: { id: `e${e.id}`, source: String(e.source), target: String(e.target), type: label }, classes: cls });
        else el.data("type", label).removeClass(CONF_CLASSES).addClass(cls);
      });
    });
    const allPinned = added.length > 0 && added.every((id) => pins.current.has(id));
    pins.current.clear();
    if (allPinned) { if (known.size === 0) fitClamped(); if (layoutRef.current === "tree-lr") cy.current!.nodes().addClass("lr"); }
    else if (added.length > 0) runLayout();
  }, [nodes, edges]);

  useEffect(() => { if (cy.current!.nodes().nonempty()) runLayout(); }, [layout]);

  // With panning off, cytoscape turns a drag on empty canvas into a box selection (no Shift needed).
  useEffect(() => { cy.current!.userPanningEnabled(mode === "pan"); }, [mode]);

  useEffect(() => {
    const { curve: cs, dir } = curve(layout, edgeStyle);
    cy.current!.style().selector("edge").style({ "curve-style": cs, "taxi-direction": dir }).update();
  }, [layout, edgeStyle]);

  useEffect(() => { const e = cy.current!.edges(); if (edgeLabels) e.addClass("labelled"); else e.removeClass("labelled"); }, [edgeLabels, edges]);

  useEffect(() => {
    const c = cy.current!;
    c.$(":selected").unselect();
    selected.forEach((id) => c.getElementById(String(id)).select());
  }, [selected.join(",")]); // joined so the effect only runs when the selection really changes

  useEffect(() => {
    const hidden = new Set(hiddenTypes);
    cy.current!.nodes().forEach((n) => { n.style("display", hidden.has(n.data("type")) ? "none" : "element"); });
  }, [hiddenTypes.join(","), nodes]);

  useEffect(() => {
    const c = cy.current!;
    c.elements().removeClass("faded hl");
    if (!highlight) return;
    const ns = new Set(highlight.nodes.map(String));
    const es = new Set(highlight.edges.map((e) => `e${e}`));
    c.elements().forEach((x) => { const id = x.id(); x.addClass((x.isNode() ? ns.has(id) : es.has(id)) ? "hl" : "faded"); });
  }, [highlight]);

  useImperativeHandle(ref, () => ({
    viewport: () => {
      const c = cy.current!;
      const positions: Viewport["positions"] = {};
      c.nodes().forEach((n) => { const p = n.position(); positions[n.id()] = { x: Math.round(p.x), y: Math.round(p.y) }; });
      return { positions, zoom: c.zoom(), pan: c.pan() };
    },
    restore: (v) => {
      const c = cy.current!;
      c.batch(() => { Object.entries(v.positions ?? {}).forEach(([id, p]) => { const n = c.getElementById(id); if (n.nonempty()) n.position(p); }); });
      if (v.zoom && v.pan) c.viewport({ zoom: v.zoom, pan: v.pan }); else fitClamped();
    },
    focus: (id) => { const n = cy.current!.getElementById(String(id)); if (n.nonempty()) cy.current!.animate({ center: { eles: n }, zoom: 1.2 }, { duration: 300 }); },
    fit: () => fitClamped(),
    relayout: runLayout,
    zoomBy: (f) => { const c = cy.current!; c.zoom({ level: c.zoom() * f, renderedPosition: { x: c.width() / 2, y: c.height() / 2 } }); },
    toModel: (clientX, clientY) => {
      const c = cy.current!;
      const box = el.current?.getBoundingClientRect();
      if (!box) return null;
      const pan = c.pan(), z = c.zoom();
      return { x: (clientX - box.left - pan.x) / z, y: (clientY - box.top - pan.y) / z };
    },
    pin: (id, pos) => { pins.current.set(String(id), pos); },
    selectAll: () => { cy.current!.nodes(":visible").select(); },
    zoomToSelection: () => {
      const c = cy.current!, s = c.$("node:selected");
      if (s.empty()) { fitClamped(); return; }
      c.animate({ fit: { eles: s, padding: 80 } }, { duration: 250, complete: () => { if (c.zoom() > 2) c.zoom({ level: 2, renderedPosition: { x: c.width() / 2, y: c.height() / 2 } }); } });
    },
    selectType: (type) => { const c = cy.current!; c.$(":selected").unselect(); c.nodes(`[type = "${type.replace(/"/g, "")}"]`).select(); },
  }), []);

  return <div ref={el} className="h-full w-full" />;
});

export default GraphView;
