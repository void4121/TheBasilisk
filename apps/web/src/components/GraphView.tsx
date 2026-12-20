// Cytoscape lives ONLY in this file so the renderer can be swapped (e.g. Sigma.js) without touching the app.
import { useEffect, useRef } from "react";
import cytoscape, { Core } from "cytoscape";
import type { Edge, Node } from "../api";

const COLORS: Record<string, string> = {
  domain: "#38bdf8", host: "#22d3ee", ip: "#a78bfa", email: "#fb923c", person: "#f472b6",
  company: "#facc15", username: "#4ade80", url: "#94a3b8", netblock: "#c084fc", port: "#f87171",
};

interface Props { nodes: Node[]; edges: Edge[]; selected: number[]; onSelect: (ids: number[]) => void }

export default function GraphView({ nodes, edges, selected, onSelect }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const cy = useRef<Core | null>(null);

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
      ],
    });
    const sync = () => onSelect(cy.current!.$("node:selected").map((n) => Number(n.id())));
    cy.current.on("select unselect", sync);
    return () => cy.current?.destroy();
  }, []);

  useEffect(() => {
    const c = cy.current!;
    const known = new Set(c.nodes().map((n) => n.id()));
    c.batch(() => {
      const ids = new Set(nodes.map((n) => String(n.id)));
      c.nodes().filter((n) => !ids.has(n.id())).remove();
      nodes.forEach((n) => { if (!known.has(String(n.id))) c.add({ data: { id: String(n.id), label: n.label || n.value, color: COLORS[n.type] ?? "#a1a1aa" } }); });
      const eids = new Set(edges.map((e) => `e${e.id}`));
      c.edges().filter((e) => !eids.has(e.id())).remove();
      edges.forEach((e) => { if (c.getElementById(`e${e.id}`).empty()) c.add({ data: { id: `e${e.id}`, source: String(e.source), target: String(e.target), type: e.type } }); });
    });
    if (nodes.length !== known.size) c.layout({ name: "cose", animate: false, fit: true, padding: 40 }).run();
  }, [nodes, edges]);

  useEffect(() => {
    const c = cy.current!;
    c.$(":selected").unselect();
    selected.forEach((id) => c.getElementById(String(id)).select());
  }, [selected.join(",")]);

  return <div ref={el} className="h-full w-full" />;
}
