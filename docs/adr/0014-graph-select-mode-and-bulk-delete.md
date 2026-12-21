# 0014 - Graph: Select/Pan drag modes, own wheel zoom, bulk entity delete

Date: 2026-12-20 · Status: accepted

## Context
Owner feedback on Kali: wheel zoom was very slow, and selecting many entities (to delete them) needed Shift+drag,
which nobody discovers. Deleting N entities sent N requests.

## Decision
- **Drag modes** (toolbar switch, keys V/H, stored in localStorage): *Select* (default) turns off cytoscape user
  panning, so a drag on empty canvas draws a selection box; *Pan* = drag moves the view (Shift+drag still boxes).
  Middle-mouse drag and Space+drag always pan. Dragging a selected node moves the whole selection (cytoscape default).
- **Own wheel zoom** in `GraphView.tsx` (cytoscape `userZoomingEnabled: false`): cytoscape's handler only zooms
  while user panning is on, and damps the first notches while it detects the device. Ours zooms towards the pointer,
  ~22 % per 100 px notch, deltaMode-aware, clamped per event.
- **Keyboard** on the graph page (ignored while typing or a dialog is open): Delete/Backspace delete the selection,
  Ctrl+A select all visible, Esc clear, 0 fit, +/- zoom. Toolbar: delete button with count, zoom to selection.
- **API**: `POST /api/v1/cases/{id}/entities/delete {ids: [...]}` (1-10000 ids) deletes entities of that case with
  their edges in one transaction; ids of other cases are ignored; returns the ids deleted. The single DELETE stays.

## Consequences
Modals and the command palette carry `role="dialog"` so graph shortcuts stay off while they are open.
