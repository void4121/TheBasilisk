"""Plugin listing and plugin actions (small JSON calls from a plugin's UI tab)."""
import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config
from ..db import get_session
from ..models import Case
from ..plugins import REGISTRY, LoadedPlugin, find_action
from ..sdk import _RUN, RunContext

router = APIRouter(prefix="/api/v1", tags=["plugins"])
ACTION_TIMEOUT = 30.0


class ActionIn(BaseModel):
    case_id: int | None = None
    params: dict = {}


def plugin_info(p: LoadedPlugin) -> dict:
    return {"id": p.id, "name": p.name, "version": p.version, "description": p.description, "error": p.error,
            "tabs": p.tabs, "actions": [{"id": m.id, "description": m.description} for m, _ in p.actions.values()],
            "transforms": [{"id": f"{p.id}.{m.id}", "name": m.name, "description": m.description,
                            "input_types": m.input_types, "output_types": m.output_types, "passive": m.passive,
                            "timeout": m.timeout or config.TRANSFORM_TIMEOUT} for m, _ in p.transforms.values()]}


@router.get("/plugins")
def list_plugins():
    return [plugin_info(p) for p in REGISTRY.values()]


@router.post("/plugins/{plugin_id}/actions/{action_id}")
async def run_action(plugin_id: str, action_id: str, body: ActionIn, db: Session = Depends(get_session)):
    """Call a plugin action. 400 = the plugin rejected the input, 502 = the plugin failed."""
    found = find_action(plugin_id, action_id)
    if not found:
        raise HTTPException(404, "unknown plugin action")
    if body.case_id is not None and not db.get(Case, body.case_id):
        raise HTTPException(404, "case not found")
    _, fn = found
    token = _RUN.set(RunContext(plugin_id, body.case_id))
    try:
        return await asyncio.wait_for(fn(body.params), ACTION_TIMEOUT)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except TimeoutError:
        raise HTTPException(504, "plugin action timed out")
    except Exception as exc:  # plugin errors must not crash the API
        raise HTTPException(502, f"plugin action failed: {type(exc).__name__}: {exc}")
    finally:
        _RUN.reset(token)
