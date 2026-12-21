from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import as_utc


Confidence = Literal["", "confirmed", "likely", "possible", "ruled_out"]
Criticality = Literal["", "info", "low", "medium", "high", "critical"]
ExploitStatus = Literal["planned", "attempted", "succeeded", "failed", "not_exploitable"]


class Intake(BaseModel):
    """Who the work is for and on what basis (ADR 0018). Printed at the top of the report. All optional."""
    client: str = Field("", max_length=300)
    case_ref: str = Field("", max_length=100)         # client's / your file number
    purpose: str = Field("", max_length=2000)         # what the client wants to know
    legal_basis: str = Field("", max_length=1000)     # e.g. FCRA permissible purpose, consent, litigation support
    authorized_by: str = Field("", max_length=300)
    authorized_on: str = Field("", max_length=10)     # YYYY-MM-DD
    retention_until: str = Field("", max_length=10)   # YYYY-MM-DD: delete the case's data after this date
    restrictions: str = Field("", max_length=2000)    # "no contact with the subject", "public sources only"


class CaseIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    scope: str = ""
    intake: Intake = Intake()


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
    subject: bool | None = None  # mark / unmark as a subject of the case (dossier, ADR 0018)
    criticality: Criticality | None = None  # analyst's asset-criticality tag (ADR 0019)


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
    subject: bool = False
    criticality: Criticality = ""


class EdgeOut(BaseModel):
    id: int
    source: int
    target: int
    type: str
    confidence: Confidence = ""
    note: str = ""
    origin: str = ""  # what created the link (transform id or "manual"); "source" is the source entity id


class EdgeIn(BaseModel):
    """Link two entities by hand (e.g. a search result found for a subject)."""
    source: int
    target: int
    type: str = Field(min_length=1, max_length=60, pattern=r"^[A-Za-z0-9_ -]+$")
    confidence: Confidence = ""
    note: str = Field("", max_length=2000)


class EdgePatch(BaseModel):
    confidence: Confidence | None = None
    note: str | None = Field(None, max_length=2000)


class ActivityOut(BaseModel):
    ts: str
    actor: str
    action: str
    detail: str


class CaptureIn(BaseModel):
    """Save a web page as evidence: HTML + screenshot (if Chromium is installed) + a hashed manifest."""
    url: str = Field(min_length=8, max_length=2000, pattern=r"^https?://")
    entity_id: int | None = None  # attach to this entity; None = to a url entity for the page (created if needed)
    note: str = Field("", max_length=2000)


class DossierItem(BaseModel):
    entity: NodeOut
    hops: int                    # 1 = linked directly to the subject
    via: EdgeOut                 # the link that connects it (closest to the subject)
    path: list[str]              # values from the subject to this item, e.g. ["jdoe", "https://github.com/jdoe"]
    notes: int
    evidence: int


class DossierSection(BaseModel):
    key: str
    title: str
    items: list[DossierItem]


class DossierOut(BaseModel):
    subject: NodeOut
    sections: list[DossierSection]
    ruled_out: int               # items hidden because their link is ruled out


class ExploitIn(BaseModel):
    """Plan / record one exploitation step (record-only; the app never launches it, ADR 0019)."""
    title: str = Field(min_length=1, max_length=300)
    entity_id: int | None = None            # the vulnerability / host / service it targets
    target: str = Field("", max_length=500)
    status: ExploitStatus = "planned"
    tool: str = Field("", max_length=120)
    technique: str = Field("", max_length=300)
    candidates: list[dict] = []             # [{title, source, ref, url}], e.g. from searchsploit
    outcome: str = Field("", max_length=5000)


class ExploitPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    entity_id: int | None = None
    clear_entity: bool = False              # detach from the entity (entity_id alone cannot express "none")
    target: str | None = Field(None, max_length=500)
    status: ExploitStatus | None = None
    tool: str | None = Field(None, max_length=120)
    technique: str | None = Field(None, max_length=300)
    candidates: list[dict] | None = None
    outcome: str | None = Field(None, max_length=5000)


class ExploitOut(BaseModel):
    id: int
    case_id: int
    entity_id: int | None
    title: str
    target: str
    status: ExploitStatus
    tool: str
    technique: str
    candidates: list[dict]
    outcome: str
    operator: str
    created_at: str
    updated_at: str


class AssetVuln(BaseModel):
    value: str                 # the CVE / finding id
    label: str
    severity: str = ""         # critical|high|medium|low|info (from the scanner or derived from EPSS/KEV)
    epss: float | None = None  # 0..1 probability of exploitation in the next 30 days (FIRST.org)
    kev: bool = False          # on CISA's Known Exploited Vulnerabilities list
    ransomware: bool = False   # KEV: known ransomware campaign use
    priority: int = 0          # 0..100 ranking used to sort findings (KEV + EPSS + severity)


class AttackSurfaceAsset(BaseModel):
    """One domain and everything reachable from it that makes up its external attack surface (ADR 0019)."""
    domain: NodeOut
    hosts: int
    ips: int
    services: list[str]        # "203.0.113.10:443/tcp (https)" style
    urls: int
    software: list[str]
    vulns: list[AssetVuln]
    criticality: Criticality = ""   # highest criticality tag among the domain's assets


class AttackSurfaceOut(BaseModel):
    assets: list[AttackSurfaceAsset]
    priority: list[AssetVuln]       # the whole case's findings, worst first
    unassigned: int                 # entities not reachable from any domain (shown as a hint)
    counts: dict[str, int]          # criticality tag -> number of assets tagged


class ExifIn(BaseModel):
    create_location: bool = False  # also add a location entity from GPS and link it to the evidence's entity


class ExifGps(BaseModel):
    lat: float
    lon: float
    value: str
    maps_url: str


class ExifOut(BaseModel):
    metadata: dict
    gps: ExifGps | None
    people: list[str]
    software: list[str]
    created_location: int | None = None  # entity id, if a location was created from GPS


class ChronoEvent(BaseModel):
    """One dated fact about a subject (ADR 0020), for the subject chronology."""
    ts: str                 # ISO date/datetime, best-effort normalised
    label: str
    kind: str               # entity | attr | evidence | note | capture
    entity: str = ""        # the entity the fact is about
    detail: str = ""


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
    meta: dict = {}  # web captures: url, final_url, status, captured_at, capture_id, part (html|screenshot|manifest)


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
    manual: str = ""  # how to install by hand (programs with no apt/pipx package), from the manifest


class ToolsOut(BaseModel):
    running: ToolInstallOut | None
    tools: list[ToolOut]
