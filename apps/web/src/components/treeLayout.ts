// Layered ("hierarchical") tree layout in plain TypeScript, independent of the graph library.
// Roots (no incoming links) go first; every other node sits one level after the node it was reached from.
// Big sibling groups (e.g. 200 subdomains of one domain) wrap into several staggered columns/rows, so the
// graph stays compact and the orthogonal link lines pass between nodes instead of through them.

export interface TreeInput { ids: string[]; edges: [string, string][]; label: (id: string) => string }
export interface TreeResult { positions: Map<string, { x: number; y: number }>; anchor: { x: number; y: number } | null }

const LR = { row: 44, sub: 230, level: 280, comp: 90 };   // left -> right: labels sit right of the node
const TB = { col: 170, sub: 80, level: 150, comp: 120 };  // top -> bottom: labels sit below the node

export function treeLayout({ ids, edges, label }: TreeInput, dir: "lr" | "tb"): TreeResult {
  const out = new Map<string, string[]>(), inn = new Map<string, string[]>();
  const push = (m: Map<string, string[]>, k: string, v: string) => { const a = m.get(k); if (a) a.push(v); else m.set(k, [v]); };
  edges.forEach(([s, t]) => { if (s !== t) { push(out, s, t); push(inn, t, s); } });
  const deg = (id: string) => (out.get(id)?.length ?? 0) + (inn.get(id)?.length ?? 0);

  const seen = new Set<string>();
  const positions = new Map<string, { x: number; y: number }>();
  let anchor: { x: number; y: number } | null = null;
  let cursor = 0; // cross-axis offset of the next component

  // Roots first (no incoming links, most children first); then anything left over (cycles).
  const starts = [...ids.filter((id) => !inn.get(id)?.length).sort((a, b) => deg(b) - deg(a)),
    ...[...ids].sort((a, b) => deg(b) - deg(a))];
  for (const start of starts) {
    if (seen.has(start)) continue;
    // BFS over the component: outgoing links first, then incoming, so a tree grows "away" from its root.
    const levels: string[][] = [[start]];
    const rank = new Map<string, number>([[start, 0]]);
    seen.add(start);
    for (let l = 0; l < levels.length; l++) {
      const next: string[] = [];
      for (const id of levels[l]) {
        for (const nb of [...(out.get(id) ?? []), ...(inn.get(id) ?? [])]) {
          if (seen.has(nb)) continue;
          seen.add(nb); rank.set(nb, next.length); next.push(nb);
        }
      }
      // keep children grouped under their parent (BFS order), alphabetical inside a parent's group
      if (next.length) levels.push(groupSort(next, levels[l], out, inn, label));
    }
    const comp = dir === "lr" ? placeLR(levels, cursor) : placeTB(levels, cursor);
    comp.pos.forEach((p, id) => positions.set(id, p));
    anchor ??= comp.pos.get(start) ?? null;
    cursor += comp.span + (dir === "lr" ? LR.comp : TB.comp);
  }
  return { positions, anchor };
}

function groupSort(next: string[], prev: string[], out: Map<string, string[]>, inn: Map<string, string[]>, label: (id: string) => string): string[] {
  const parentIdx = new Map(prev.map((id, i) => [id, i]));
  const key = (id: string) => {
    const ps = [...(inn.get(id) ?? []), ...(out.get(id) ?? [])].map((p) => parentIdx.get(p)).filter((i): i is number => i !== undefined);
    return ps.length ? Math.min(...ps) : 1e9;
  };
  return [...next].sort((a, b) => key(a) - key(b) || label(a).localeCompare(label(b)));
}

/** Max nodes in one column (LR) or row (TB) before a sibling group wraps. */
const wrapAt = (n: number, min: number) => Math.max(min, Math.ceil(Math.sqrt(n * 3)));

function placeLR(levels: string[][], top: number) {
  const pos = new Map<string, { x: number; y: number }>();
  let x = 0, span = 0;
  const layout = levels.map((lv) => { const rows = Math.min(lv.length, wrapAt(lv.length, 12)); return { lv, rows, cols: Math.ceil(lv.length / rows) }; });
  layout.forEach(({ rows }) => { span = Math.max(span, rows * LR.row); });
  for (const { lv, rows, cols } of layout) {
    lv.forEach((id, i) => {
      const c = Math.floor(i / rows), r = i % rows;
      const inCol = c === cols - 1 ? lv.length - c * rows : rows;           // last column may be shorter
      const y = top + span / 2 + (r - (inCol - 1) / 2) * LR.row + (c % 2 ? LR.row / 2 : 0);
      pos.set(id, { x: x + c * LR.sub, y });
    });
    x += (cols - 1) * LR.sub + LR.level;
  }
  return { pos, span };
}

function placeTB(levels: string[][], left: number) {
  const pos = new Map<string, { x: number; y: number }>();
  let y = 0, span = 0;
  const layout = levels.map((lv) => { const per = Math.min(lv.length, wrapAt(lv.length, 10)); return { lv, per, rows: Math.ceil(lv.length / per) }; });
  layout.forEach(({ per }) => { span = Math.max(span, per * TB.col); });
  for (const { lv, per, rows } of layout) {
    lv.forEach((id, i) => {
      const r = Math.floor(i / per), c = i % per;
      const inRow = r === rows - 1 ? lv.length - r * per : per;
      pos.set(id, { x: left + span / 2 + (c - (inRow - 1) / 2) * TB.col + (r % 2 ? TB.col / 2 : 0), y: y + r * TB.sub });
    });
    y += (rows - 1) * TB.sub + TB.level;
  }
  return { pos, span };
}
