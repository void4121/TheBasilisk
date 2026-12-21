"""In-process event bus (ADR 0017). Core code emits; subscribers react. Small on purpose: no queue, no threads.

Events:
  entities_added  case_id, entity_ids (only NEW entities), graph_id, depth (0 = added by hand, n = by an
                  automation chain n steps deep), job_id (None when added by hand)

A subscriber that raises is logged and skipped: one broken reaction must not break the writer that emitted.
"""
import logging
from collections import defaultdict
from typing import Any, Callable

log = logging.getLogger("osint.events")
_subs: dict[str, list[Callable[..., Any]]] = defaultdict(list)


def subscribe(event: str, fn: Callable[..., Any]) -> None:
    """Call fn(**payload) whenever `event` is emitted (idempotent per function)."""
    if fn not in _subs[event]:
        _subs[event].append(fn)


def emit(event: str, **payload: Any) -> None:
    for fn in list(_subs[event]):
        try:
            fn(**payload)
        except Exception:  # noqa: BLE001
            log.exception("event %s: subscriber %s failed", event, getattr(fn, "__name__", fn))
