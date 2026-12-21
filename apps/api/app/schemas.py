from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import as_utc


class CaseIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    scope: str = ""


class CaseOut(CaseIn):
    id: int


class EntityIn(BaseModel):
    type: str = Field(min_length=1, max_length=40)
    value: str = Field(min_length=1, max_length=1000)
    graph_id: int | None = None  # graph to show it in; None = the case's main graph


class EntityPatch(BaseModel):
    """Rename an entity. Omitted fields keep their value; an empty label means "show the value"."""
    value: str | None = Field(default=None, min_length=1, max_length=1000)
    label: str | None = Field(default=None, max_length=1000)
    merge: bool = False  # the new value already exists: fold this entity into that one instead of failing (409)


class EntityIdsIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=10000)


class RunIn(BaseModel):
    transform: str  # "<plugin_id>.<transform_id>"
    entity_ids: list[int]
    options: dict = {}
    graph_id: int | None = None  # results are shown in this graph of the case; None = the main graph


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    case_id: int
    kind: str
    target: str
    params: dict
    status: str  # queued | running | succeeded | failed | cancelled
    result: dict
    error: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    _utc = field_validator("created_at", "started_at", "finished_at")(lambda v: as_utc(v))


class NodeOut(BaseModel):
    id: int
    type: str
    value: str
    label: str
    attrs: dict
    source: str


class EdgeOut(BaseModel):
    id: int
    source: int
    target: int
    type: str


class GraphOut(BaseModel):
    nodes: list[NodeOut]
    edges: list[EdgeOut]


class PathOut(BaseModel):
    found: bool
    nodes: list[int]
    edges: list[int]  # edge ids, in order


class ViewIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    positions: dict[str, dict[str, float]] = {}  # node id -> {"x", "y"}
    hidden_types: list[str] = []
    zoom: float | None = None
    pan: dict[str, float] | None = None


class ViewOut(ViewIn):
    id: int


class CaseGraphOut(BaseModel):
    id: int
    name: str
    main: bool
    entity_ids: list[int]  # entities shown in this graph


class CaseGraphIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class BreakOutIn(BaseModel):
    """Make a new graph from these entities and everything that hangs off them in the source graph."""
    entity_ids: list[int] = Field(min_length=1, max_length=10000)
    name: str = Field(min_length=1, max_length=100)
    move: bool = True  # also take the branch out of the source graph (the start entities stay in both)


class BreakOutOut(BaseModel):
    graph: CaseGraphOut
    moved: int  # entities taken out of the source graph


class DataInfoOut(BaseModel):
    data_dir: str
    cases_dir: str
    evidence_dir: str
    custom: bool  # set with OSINT_DATA_DIR
    usage: list[dict]  # [{"name", "bytes"}], biggest first
    restore_pending: bool = False  # a backup was uploaded and will be restored at the next start


class AutoRuleIn(BaseModel):
    entity_type: str = Field(min_length=1, max_length=40)
    transform: str = Field(min_length=3, max_length=200)  # "<plugin>.<transform>"


class AutoRulePatch(BaseModel):
    enabled: bool


class AutoRuleOut(AutoRuleIn):
    id: int
    enabled: bool
    problem: str | None  # why the rule can't run (e.g. its plugin is gone), or None


# ---- response models for the remaining routes (ADR 0017): the UI's types are generated from these ----------
class NoteOut(BaseModel):
    id: int
    entity_id: int | None
    body: str
    created_at: str
    updated_at: str


class EvidenceOut(BaseModel):
    id: int
    entity_id: int | None
    filename: str
    description: str
    size: int
    sha256: str
    created_at: str


class TimelineEventOut(BaseModel):
    ts: str
    kind: Literal["entity", "job", "note", "evidence"]
    text: str
    source: str | None = None
    job_id: int | None = None


class TransformOut(BaseModel):
    id: str
    name: str
    description: str
    input_types: list[str]
    output_types: list[str]
    passive: bool
    timeout: float
    needs_options: bool


class PluginTabOut(BaseModel):
    id: str
    title: str
    component: str
    placement: Literal["case", "global"]


class PluginActionOut(BaseModel):
    id: str
    description: str


class PluginOut(BaseModel):
    id: str
    name: str
    version: str
    description: str
    error: str | None
    transforms: list[TransformOut]
    tabs: list[PluginTabOut]
    actions: list[PluginActionOut]
    has_settings: bool


SettingValue = str | int | bool | None


class PluginSettingOut(BaseModel):
    key: str
    label: str
    type: Literal["string", "secret", "bool", "int", "choice"]
    help: str = ""
    default: SettingValue = None
    choices: list[str] | None = None
    value: SettingValue
    is_set: bool | None  # secrets only: whether a value is stored (the value itself is never returned)


class AuthUserOut(BaseModel):
    username: str


class AuthStatusOut(BaseModel):
    auth_disabled: bool
    setup_required: bool
    user: AuthUserOut | None


class ToolMethodOut(BaseModel):
    method: Literal["apt", "pipx"]
    package: str
    command: str


class ToolInstallOut(BaseModel):
    id: int
    bin: str
    method: str
    package: str
    status: Literal["running", "done", "failed"]
    returncode: int | None
    log: list[str]
    command: str


class ToolOut(BaseModel):
    plugin_id: str
    plugin: str
    bin: str
    purpose: str
    path: str | None
    version: str
    methods: list[ToolMethodOut]


class ToolsOut(BaseModel):
    running: ToolInstallOut | None
    tools: list[ToolOut]
