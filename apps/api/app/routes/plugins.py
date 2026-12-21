"""Plugin listing and plugin actions (small JSON calls from a plugin's UI tab)."""
import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config, settings
from ..db import get_session
from ..models import Case
from ..plugins import REGISTRY, LoadedPlugin, find_action
from ..sdk import _RUN, RunContext
from ..schemas import PluginOut, PluginSettingOut

router = APIRouter(prefix="/api/v1", tags=["plugins"])
ACTION_TIMEOUT = 30.0


class ActionIn(BaseModel):
    case_id: int | None = None
    params: dict = {}


def plugin_info(p: LoadedPlugin) -> dict:
    return {"id": p.id, "name": p.name, "version": p.version, "description": p.description, "error": p.error,
            "tabs": p.tabs, "has_settings": bool(p.settings),
            "actions": [{"id": m.id, "description": m.description} for m, _ in p.actions.values()],
            "transforms": [{"id": f"{p.id}.{m.id}", "name": m.name, "description": m.description,
                            "input_types": m.input_types, "output_types": m.output_types, "passive": m.passive,
                            "timeout": m.timeout or config.TRANSFORM_TIMEOUT, "needs_options": m.needs_options} for m, _ in p.transforms.values()]}


@router.get("/plugins", response_model=list[PluginOut])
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
    meta, fn = found
    token = _RUN.set(RunContext(plugin_id, body.case_id))
    try:
        return await asyncio.wait_for(fn(body.params), meta.timeout or ACTION_TIMEOUT)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except TimeoutError:
        raise HTTPException(504, "plugin action timed out")
    except Exception as exc:  # plugin errors must not crash the API
        raise HTTPException(502, f"plugin action failed: {type(exc).__name__}: {exc}")
    finally:
        _RUN.reset(token)


class SettingsIn(BaseModel):
    values: dict  # key -> value; for secrets: a string sets it, null deletes it


def _plugin(plugin_id: str) -> LoadedPlugin:
    p = REGISTRY.get(plugin_id)
    if p is None:
        raise HTTPException(404, "unknown plugin")
    return p


def _settings_view(p: LoadedPlugin) -> list[dict]:
    values, secrets_set = settings.effective(p.id, p.settings), settings.secret_keys_set(p.id)
    return [{**spec, "value": None if spec["type"] == "secret" else values[spec["key"]],
             "is_set": spec["key"] in secrets_set if spec["type"] == "secret" else None} for spec in p.settings]


@router.get("/plugins/{plugin_id}/settings", response_model=list[PluginSettingOut])
def get_settings(plugin_id: str):
    """The plugin's declared settings with current values. Secret values are never returned, only `is_set`."""
    return _settings_view(_plugin(plugin_id))


@router.put("/plugins/{plugin_id}/settings", response_model=list[PluginSettingOut])
def put_settings(plugin_id: str, body: SettingsIn):
    """Update some settings. Unknown keys or bad values -> 400 and nothing is changed."""
    p = _plugin(plugin_id)
    specs = {s["key"]: s for s in p.settings}
    clean: dict = {}
    for key, value in body.values.items():
        spec = specs.get(key)
        if spec is None:
            raise HTTPException(400, f"unknown setting {key!r}")
        try:
            clean[key] = None if value is None else settings.coerce(spec, value)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    for key, value in clean.items():
        if specs[key]["type"] == "secret":
            settings.set_secret(p.id, key, value or None)
        else:
            settings.set_value(p.id, key, value)
    return _settings_view(p)
