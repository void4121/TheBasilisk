"""Plugin discovery. Reads /plugins/*/plugin.yaml and imports the declared entry file.

A broken plugin is recorded with an error and skipped; it never stops the app.
"""
import asyncio
import importlib.util
from dataclasses import dataclass, field

import yaml

from . import config
from .sdk import EdgeOut, EntityOut, InputEntity, TransformMeta

SCHEMA_VERSION = 1


@dataclass
class LoadedPlugin:
    id: str
    name: str
    version: str
    description: str
    error: str | None = None
    transforms: dict[str, tuple[TransformMeta, object]] = field(default_factory=dict)


REGISTRY: dict[str, LoadedPlugin] = {}


def load_plugins() -> None:
    REGISTRY.clear()
    for manifest in sorted(config.PLUGINS_DIR.glob("*/plugin.yaml")):
        folder = manifest.parent
        try:
            meta = yaml.safe_load(manifest.read_text())
            if meta.get("schema_version") != SCHEMA_VERSION:
                raise ValueError(f"unsupported schema_version {meta.get('schema_version')}")
            plugin = LoadedPlugin(meta["id"], meta["name"], str(meta["version"]), meta.get("description", ""))
        except Exception as exc:
            REGISTRY[folder.name] = LoadedPlugin(folder.name, folder.name, "?", "", error=f"bad manifest: {exc}")
            continue
        try:
            entry = folder / meta.get("entry", "backend/transforms.py")
            spec = importlib.util.spec_from_file_location(f"osint_plugin_{plugin.id}", entry)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            for obj in vars(mod).values():
                m = getattr(obj, "_transform_meta", None)
                if m:
                    plugin.transforms[m.id] = (m, obj)
        except Exception as exc:
            plugin.error = f"failed to load: {exc}"
        REGISTRY[plugin.id] = plugin


def find_transform(full_id: str):
    plugin_id, _, tid = full_id.partition(".")
    plugin = REGISTRY.get(plugin_id)
    if not plugin or tid not in plugin.transforms:
        return None
    return plugin.transforms[tid]


async def run_transform(fn, inputs: list[InputEntity], options: dict) -> list:
    async def collect():
        return [item async for item in fn(inputs, options)]
    return await asyncio.wait_for(collect(), timeout=config.TRANSFORM_TIMEOUT)


__all__ = ["REGISTRY", "load_plugins", "find_transform", "run_transform", "EntityOut", "EdgeOut"]
