"""Plugin settings (DB) and secrets (data/secrets.json, mode 0600) - ADR 0006.

Plugins declare settings in plugin.yaml; they read them via app.sdk.get_setting / get_secret, which only
ever see the calling plugin's own values. Secret values are never returned by the API and are masked
in job output.
"""
import json
import os
import re
import tempfile
import threading
from typing import Any

from sqlalchemy import select

from . import config
from .db import SessionLocal
from .models import PluginSetting

KEY = re.compile(r"^[a-z0-9_]{1,64}$")
TYPES = {"string", "secret", "bool", "int", "choice"}
_lock = threading.Lock()


def parse_settings(raw: Any) -> list[dict[str, Any]]:
    """Validate the manifest `settings:` list. Raises ValueError."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("settings must be a list")
    out, seen = [], set()
    for s in raw:
        if not isinstance(s, dict) or not KEY.match(str(s.get("key", ""))):
            raise ValueError(f"setting needs a key of a-z0-9_: {s!r}")
        typ = s.get("type", "string")
        if typ not in TYPES:
            raise ValueError(f"setting {s['key']}: type must be one of {sorted(TYPES)}")
        if s["key"] in seen:
            raise ValueError(f"duplicate setting {s['key']}")
        seen.add(s["key"])
        item = {"key": s["key"], "label": str(s.get("label", s["key"])), "type": typ,
                "help": str(s.get("help", "")), "default": s.get("default")}
        if typ == "choice":
            if not isinstance(s.get("choices"), list) or not s["choices"]:
                raise ValueError(f"setting {s['key']}: choice needs a 'choices' list")
            item["choices"] = [str(c) for c in s["choices"]]
        if typ == "secret":
            item["default"] = None  # secrets never have defaults in a manifest
        out.append(item)
    return out


def coerce(spec: dict[str, Any], value: Any) -> Any:
    """Convert a submitted value to the setting's type. Raises ValueError."""
    typ = spec["type"]
    if typ == "bool":
        if isinstance(value, bool):
            return value
        raise ValueError(f"{spec['key']}: expected true/false")
    if typ == "int":
        if isinstance(value, bool) or not isinstance(value, (int, str)) or not str(value).lstrip("-").isdigit():
            raise ValueError(f"{spec['key']}: expected a whole number")
        return int(value)
    value = str(value)
    if len(value) > 4000:
        raise ValueError(f"{spec['key']}: too long")
    if typ == "choice" and value not in spec["choices"]:
        raise ValueError(f"{spec['key']}: must be one of {spec['choices']}")
    return value


# --- non-secret values -------------------------------------------------------------------------
def get_values(plugin_id: str) -> dict[str, Any]:
    with SessionLocal() as db:
        rows = db.scalars(select(PluginSetting).where(PluginSetting.plugin_id == plugin_id)).all()
        return {r.key: r.value.get("v") for r in rows}


def set_value(plugin_id: str, key: str, value: Any) -> None:
    with SessionLocal() as db:
        row = db.scalar(select(PluginSetting).where(PluginSetting.plugin_id == plugin_id, PluginSetting.key == key))
        if value is None:
            if row:
                db.delete(row)
        elif row:
            row.value = {"v": value}
        else:
            db.add(PluginSetting(plugin_id=plugin_id, key=key, value={"v": value}))
        db.commit()


# --- secrets -------------------------------------------------------------------------------------
def _secrets_path():
    return config.DATA_DIR / "secrets.json"


def _load_secrets() -> dict[str, dict[str, str]]:
    try:
        return json.loads(_secrets_path().read_text())
    except FileNotFoundError:
        return {}


def _save_secrets(data: dict[str, dict[str, str]]) -> None:
    path = _secrets_path()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".secrets-")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)  # atomic
    except BaseException:
        os.unlink(tmp)
        raise


def get_secret(plugin_id: str, key: str) -> str | None:
    return _load_secrets().get(plugin_id, {}).get(key)


def secret_keys_set(plugin_id: str) -> set[str]:
    return set(_load_secrets().get(plugin_id, {}))


def secret_values(plugin_id: str) -> list[str]:
    """All secret values of a plugin (for masking job output)."""
    return [v for v in _load_secrets().get(plugin_id, {}).values() if v]


def set_secret(plugin_id: str, key: str, value: str | None) -> None:
    """Store (or with None, delete) a secret."""
    with _lock:
        data = _load_secrets()
        bucket = data.setdefault(plugin_id, {})
        if value:
            bucket[key] = value
        else:
            bucket.pop(key, None)
        if not bucket:
            data.pop(plugin_id, None)
        _save_secrets(data)


def effective(plugin_id: str, specs: list[dict[str, Any]]) -> dict[str, Any]:
    """Non-secret values with manifest defaults filled in."""
    stored = get_values(plugin_id)
    return {s["key"]: stored.get(s["key"], s["default"]) for s in specs if s["type"] != "secret"}
