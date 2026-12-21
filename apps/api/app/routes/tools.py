"""Tools page: which programs the plugins need, installed or not, and one-click installs (ADR 0015)."""
import asyncio

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import tools
from ..plugins import REGISTRY
from ..schemas import ToolInstallOut, ToolsOut

router = APIRouter(prefix="/api/v1/tools", tags=["tools"])


class InstallIn(BaseModel):
    plugin_id: str = Field(max_length=64)
    bin: str = Field(max_length=64)
    method: str = Field(pattern="^(apt|pipx)$")


def _declared(plugin_id: str, bin_name: str) -> dict:
    p = REGISTRY.get(plugin_id)
    tool = next((t for t in (p.tools if p else []) if t["bin"] == bin_name), None)
    if not tool:
        raise HTTPException(404, "no plugin declares that tool")
    return tool


@router.get("", response_model=ToolsOut)
async def list_tools():
    """Every tool declared by a plugin manifest, with path and version if installed."""
    rows = [(p, t) for p in REGISTRY.values() for t in p.tools]
    paths = [tools.which(t["bin"]) for _, t in rows]
    versions = await asyncio.gather(*(tools.version_of(path, t["version_args"]) if path else asyncio.sleep(0, "")
                                      for path, (_, t) in zip(paths, rows)))
    current = tools.running()
    return {
        "running": current.info() if current else None,
        "tools": [{"plugin_id": p.id, "plugin": p.name, "bin": t["bin"], "purpose": t["purpose"], "path": path, "manual": t.get("manual", ""),
                   "version": v, "methods": [{"method": m, "package": t[m], "command": tools.copy_command(m, t[m])}
                                             for m in tools.METHODS if t.get(m)]}
                  for (p, t), path, v in zip(rows, paths, versions)],
    }


@router.post("/install", response_model=ToolInstallOut)
async def install(body: InstallIn):
    """Install a declared tool with its declared package (409 if another install is running)."""
    tool = _declared(body.plugin_id, body.bin)
    package = tool.get(body.method)
    if not package:
        raise HTTPException(400, f"{body.bin} has no {body.method} package")
    try:
        return tools.start_install(body.bin, body.method, package).info()
    except ValueError as exc:
        raise HTTPException(409 if "running" in str(exc) else 400, str(exc))


@router.get("/installs/{install_id}", response_model=ToolInstallOut)
def install_status(install_id: int):
    inst = tools.INSTALLS.get(install_id)
    if not inst:
        raise HTTPException(404, "install not found")
    return inst.info()
