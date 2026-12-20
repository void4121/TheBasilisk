"""
PLUGIN SDK - the ONLY module plugins may import from the core.

A plugin exposes transforms: async generators that take input entities and yield
EntityOut / EdgeOut objects. The core persists them and records provenance.
Transforms may also yield LogLine objects: progress/output text that is streamed live to the
UI and stored in the job's history, but never turned into graph data.

    from app.sdk import transform, InputEntity, EntityOut, EdgeOut

    @transform(id="email_to_domain", name="Email -> Domain",
               input_types=["email"], output_types=["domain"], passive=True)
    async def email_to_domain(inputs, options):
        for e in inputs:
            d = EntityOut("domain", e.value.split("@")[1])
            yield d
            yield EdgeOut(e.type, e.value, d.type, d.value, "belongs_to")
"""
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class InputEntity:
    type: str
    value: str
    attrs: dict[str, Any] = field(default_factory=dict)


@dataclass
class EntityOut:
    type: str
    value: str
    label: str | None = None
    attrs: dict[str, Any] = field(default_factory=dict)


@dataclass
class EdgeOut:
    source_type: str
    source_value: str
    target_type: str
    target_value: str
    type: str


@dataclass
class LogLine:
    """Human-readable output from a transform. `stream` is "stdout" or "stderr"."""
    text: str
    stream: str = "stdout"


@dataclass
class TransformMeta:
    id: str
    name: str
    description: str
    input_types: list[str]
    output_types: list[str]
    passive: bool  # False = touches the target directly -> scope check + warning in UI


def transform(*, id: str, name: str, input_types: list[str], output_types: list[str] | None = None,
              passive: bool = True, description: str = "") -> Callable:
    def wrap(fn):
        fn._transform_meta = TransformMeta(id, name, description, input_types, output_types or [], passive)
        return fn
    return wrap
