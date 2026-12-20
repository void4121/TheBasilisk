# 0011 - UI shell redesign: top bar + profile menu, grouped sidebar, resizable workspace, Maltego-style graph

Date: 2026-12-20 · Status: accepted

## Context
The owner found the UI cramped and hard to use: a flat sidebar mixing pages and settings, fixed-size panels,
a single node zoomed to fill the screen, and an unreadable force layout for big fan-outs (e.g. 150 subdomains).

## Decision
- **Shell** (`App.tsx`): top bar (`TopBar.tsx`) with a case switcher (new case / case settings & scope in a modal,
  `CaseDialog.tsx`), a scope badge, a Ctrl+K search button, a running-jobs indicator and a **profile menu**
  (top-right avatar) holding *Plugins & API keys*, *Account & password* and *Log out*.
- **Sidebar** (`Sidebar.tsx`), collapsible to an icon rail: **Case** (Graph, Notes, Evidence, Report) and **Tools**
  (plugin tabs). Plugins and Account are no longer sidebar items.
- **Timeline** removed from the UI at the owner's request. `GET /cases/{id}/timeline` stays (unchanged API).
- **Graph workspace** (`GraphPage.tsx`): entity palette | toolbar + canvas | inspector, jobs dock below. Every divider
  is draggable (`Splitter.tsx`), panels collapse, sizes and preferences persist in `localStorage` (`useStored`, UI only).
- **Entity palette** (`EntityPalette.tsx`): quick-add box with type auto-detection (`entityTypes.ts:detectType`) and a
  searchable, categorised list of entity types; drag a type onto the canvas to create an entity at that spot.
- **Entity catalog** (`entityTypes.ts`): label, category, colour and icon per type; unknown plugin types get a neutral
  style. New types: asn, certificate, phone, location, software, vulnerability (the backend already accepted any type).
- **Graph** (`GraphView.tsx`, still the only cytoscape importer): icon nodes, layouts *Tree →* (default), *Tree ↓*,
  Organic, Circular, Concentric, Block; link lines Auto/Straight/Orthogonal/Curved (orthogonal = rounded taxi edges,
  the default for trees); auto-zoom clamped between 0.75 and 1.15 so neither a lone node nor a big graph is unreadable
  (*Fit* shows everything); right-click context menu with transforms; legend with per-type counts to hide/show types.
  The tree layout is our own (`treeLayout.ts`, no dependency): BFS levels from roots, big sibling groups wrap into
  staggered columns so orthogonal lines run between nodes.
- **Inspector** (`Inspector.tsx`): case overview (counts per type, click to select all) when nothing is selected;
  details, attribute table, filterable transforms grouped by plugin, entity notes/evidence when something is.
- `@osint/plugin-ui` `ui` gained `ghost`, `iconBtn`, `sectionTitle`, `page` (additive; existing exports unchanged).

## Consequences
- New pages/tools: add a sidebar entry in `App.tsx` (`groups`) and, for plugin tabs, an icon in `TAB_ICONS`.
- Icons are inline static SVG strings in `icons.tsx` (no icon package); graph nodes use them as data: URIs.
