"""Plugin discovery. Reads /plugins/*/plugin.yaml and imports the declared entry file.

A broken plugin is recorded with an error and skipped; it never stops the app.
The entry file is loaded as a module of a per-plugin package (`osint_plugin_<id>`) whose path is the
entry's folder, so a plugin may split its code: `from .parse import parse_xml` inside backend/.
"""
import importlib.util
import re
import sys
import types
from dataclasses import dataclass, field
from typing import Any

import yaml

from . import config
from .sdk import ActionMeta, TransformMeta
from .settings import parse_settings
from .tools import parse_tools

SCHEMA_VERSION = 1
PLUGIN_ID = re.compile(r"^[a-z0-9_]{1,64}$")
TAB_ID = re.compile(r"^[a-z0-9_]{1,64}$")
COMPONENT = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
PLACEMENTS = {"case", "global"}


@dataclass
class LoadedPlugin:
    id: str
    name: str
    version: str
    description: str
    error: str | None = None
    transforms: dict[str, tuple[TransformMeta, Any]] = field(default_factory=dict)
    actions: dict[str, tuple[ActionMeta, Any]] = field(default_factory=dict)
    tabs: list[dict[str, str]] = field(default_factory=list)
    settings: list[dict[str, Any]] = field(default_factory=list)  # validated by app.settings.parse_settings
    tools: list[dict[str, Any]] = field(default_factory=list)     # validated by app.tools.parse_tools
    module: types.ModuleType | None = None


REGISTRY: dict[str, LoadedPlugin] = {}


def parse_tabs(ui: Any) -> list[dict[str, str]]:
    """Validate the manifest `ui:` section. Raises ValueError with a readable message."""
    if ui is None:
        return []
    if not isinstance(ui, dict) or not isinstance(ui.get("tabs", []), list):
        raise ValueError("ui must be a mapping with a 'tabs' list")
    tabs = []
    for t in ui.get("tabs", []):
        if not isinstance(t, dict):
            raise ValueError("each ui tab must be a mapping")
        tab = {"id": str(t.get("id", "")), "title": str(t.get("title", "")),
               "component": str(t.get("component", "")), "placement": str(t.get("placement", "case"))}
        if not TAB_ID.match(tab["id"]) or not tab["title"] or not COMPONENT.match(tab["component"]):
            raise ValueError(f"ui tab needs id (a-z0-9_), title and component (identifier): {t!r}")
        if tab["placement"] not in PLACEMENTS:
            raise ValueError(f"ui tab placement must be one of {sorted(PLACEMENTS)}")
        tabs.append(tab)
    return tabs


def _import_entry(plugin_id: str, entry) -> types.ModuleType:
    pkg_name = f"osint_plugin_{plugin_id}"
    for name in [n for n in sys.modules if n == pkg_name or n.startswith(pkg_name + ".")]:
        del sys.modules[name]  # reload cleanly
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(entry.parent)]
    sys.modules[pkg_name] = pkg
    mod_name = f"{pkg_name}.{entry.stem}"
    spec = importlib.util.spec_from_file_location(mod_name, entry)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_one(manifest) -> LoadedPlugin:
    folder = manifest.parent
    try:
        meta = yaml.safe_load(manifest.read_text())
        if meta.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version {meta.get('schema_version')}")
        if not PLUGIN_ID.match(str(meta.get("id", ""))):
            raise ValueError("id must be 1-64 chars of a-z, 0-9, _")
        plugin = LoadedPlugin(meta["id"], meta["name"], str(meta["version"]), meta.get("description", ""))
        plugin.tabs = parse_tabs(meta.get("ui"))
        plugin.settings = parse_settings(meta.get("settings"))
        plugin.tools = parse_tools(meta.get("tools"))
    except Exception as exc:
        return LoadedPlugin(folder.name, folder.name, "?", "", error=f"bad manifest: {exc}")
    try:
        plugin.module = _import_entry(plugin.id, folder / meta.get("entry", "backend/transforms.py"))
        for obj in vars(plugin.module).values():
            if m := getattr(obj, "_transform_meta", None):
                plugin.transforms[m.id] = (m, obj)
            if a := getattr(obj, "_action_meta", None):
                plugin.actions[a.id] = (a, obj)
    except Exception as exc:
        plugin.error = f"failed to load: {exc}"
    return plugin


def load_plugins() -> None:
    REGISTRY.clear()
    for manifest in sorted(config.PLUGINS_DIR.glob("*/plugin.yaml")):
        plugin = _load_one(manifest)
        REGISTRY[plugin.id] = plugin


def find_transform(full_id: str):
    plugin_id, _, tid = full_id.partition(".")
    plugin = REGISTRY.get(plugin_id)
    if not plugin or tid not in plugin.transforms:
        return None
    return plugin.transforms[tid]


def find_action(plugin_id: str, action_id: str):
    plugin = REGISTRY.get(plugin_id)
    if not plugin or action_id not in plugin.actions:
        return None
    return plugin.actions[action_id]


__all__ = ["REGISTRY", "load_plugins", "find_transform", "find_action", "parse_tabs"]
