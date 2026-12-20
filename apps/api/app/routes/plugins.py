from fastapi import APIRouter

from .. import config
from ..plugins import REGISTRY

router = APIRouter(prefix="/api/v1", tags=["plugins"])


@router.get("/plugins")
def list_plugins():
    return [{"id": p.id, "name": p.name, "version": p.version, "description": p.description, "error": p.error,
             "transforms": [{"id": f"{p.id}.{m.id}", "name": m.name, "description": m.description,
                             "input_types": m.input_types, "output_types": m.output_types, "passive": m.passive,
                             "timeout": m.timeout or config.TRANSFORM_TIMEOUT}
                            for m, _ in p.transforms.values()]} for p in REGISTRY.values()]
