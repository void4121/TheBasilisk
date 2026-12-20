// Cytoscape lives ONLY in this file so the renderer can be swapped (e.g. Sigma.js) without touching the app.
import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import cytoscape, { Core } from "cytoscape";
import type { Edge, Node } from "../api";

export const COLORS: Record<string, string> = {
  domain: "#38bdf8", host: "#22d3ee", ip: "#a78bfa", email: "#fb923c", person: "#f472b6",
  company: "#facc15", username: "#4ade80", url: "#94a3b8", netblock: "#c084fc", port: "#f87171",
};

export interface Viewport { positions: Record<string, { x: number; y: number }>; zoom: number; pan: { x: number; y: number } }

/** Imperative operations the app may call on the graph (keeps cytoscape out of other files). */
export interface GraphHandle {
  viewport: () => Viewport;
  restore: (v: Partial<Viewport>) => void;
  focus: (id: number) => void;
  fit: () => void;
  relayout: () => void;
}

interface Props {
  nodes: Node[];
  edges: Edge[];
  selected: number[];
  onSelect: (ids: number[]) => void;
  hiddenTypes?: string[];
  highlight?: { nodes: number[]; edges: number[] } | null;
}

const GraphView = forwardRef<GraphHandle, Props>(function GraphView({ nodes, edges, selected, onSelect, hiddenTypes = [], highlight = null }, ref) {
  const el = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);
  const select = useRef(onSelect);
  select.current = onSelect;

  useEffect(() => {
    cy.current = cytoscape({
      container: el.current,
      wheelSensitivity: 0.3,
      style: [
        { selector: "node", style: { label: "data(label)", color: "#e4e4e7", "font-size": 10, "text-valign": "bottom",
            "text-margin-y": 4, "background-color": "data(color)", width: 28, height: 28, "text-max-width": "120px", "text-wrap": "ellipsis" } },
        { selector: "node:selected", style: { "border-width": 3, "border-color": "#fff" } },
        { selector: "edge", style: { width: 1.5, "line-color": "#52525b", "target-arrow-color": "#52525b", "target-arrow-shape": "triangle",
            "curve-style": "bezier", label: "data(type)", "font-size": 8, color: "#a1a1aa" } },
        { selector: ".faded", style: { opacity: 0.15 } },
        { selector: "edge.hl", style: { width: 4, "line-color": "#facc15", "target-arrow-color": "#facc15" } },
        { selector: "node.hl", style: { "border-width": 4, "border-color": "#facc15" } },
      ],
    });
    const sync = () => select.current(cy.current!.$("node:selected").map((n) => Number(n.id())));
    cy.current.on("select unselect", sync);
    return () => cy.current?.destroy();
  }, []);

  useEffect(() => {
    const c = cy.current!;
    const known = new Set(c.nodes().map((n) => n.id()));
    let added = 0;
    c.batch(() => {
      const ids = new Set(nodes.map((n) => String(n.id)));
      c.nodes().filter((n) => !ids.has(n.id())).remove();
      nodes.forEach((n) => {
        if (!known.has(String(n.id))) { added++; c.add({ data: { id: String(n.id), type: n.type, label: n.label || n.value, color: COLORS[n.type] ?? "#a1a1aa" } }); }
      });
      const eids = new Set(edges.map((e) => `e${e.id}`));
      c.edges().filter((e) => !eids.has(e.id())).remove();
      edges.forEach((e) => { if (c.getElementById(`e${e.id}`).empty()) c.add({ data: { id: `e${e.id}`, source: String(e.source), target: String(e.target), type: e.type } }); });
    });
    if (added > 0) c.layout({ name: "cose", animate: false, fit: true, padding: 40 }).run();
  }, [nodes, edges]);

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
      if (v.zoom && v.pan) c.viewport({ zoom: v.zoom, pan: v.pan }); else c.fit(undefined, 40);
    },
    focus: (id) => { const n = cy.current!.getElementById(String(id)); if (n.nonempty()) cy.current!.animate({ center: { eles: n }, zoom: 1.5 }, { duration: 300 }); },
    fit: () => cy.current!.fit(undefined, 40),
    relayout: () => cy.current!.layout({ name: "cose", animate: false, fit: true, padding: 40 }).run(),
  }), []);

  return <div ref={el} className="h-full w-full" />;
});

export default GraphView;
