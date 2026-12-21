from datetime import datetime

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
