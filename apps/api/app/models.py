"""Core tables. Plugin-private data must NOT go here (see docs/ARCHITECTURE.md)."""
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; every timestamp we store is UTC, so say so."""
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


class Case(Base):
    __tablename__ = "cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    scope: Mapped[str] = mapped_column(Text, default="")  # one domain/IP/CIDR per line
    # Client, purpose, legal basis, authorization, retention (ADR 0018); keys: see schemas.Intake
    intake: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Entity(Base):
    __tablename__ = "entities"
    __table_args__ = (UniqueConstraint("case_id", "type", "value"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(40), index=True)
    value: Mapped[str] = mapped_column(String(1000))
    label: Mapped[str] = mapped_column(String(1000), default="")
    attrs: Mapped[dict] = mapped_column(JSON, default=dict)
    source: Mapped[str] = mapped_column(String(200), default="manual")  # provenance: who created it
    subject: Mapped[bool] = mapped_column(default=False)  # a person/org the case is about: has a dossier (ADR 0018)
    # analyst's asset criticality (ADR 0019): "" (unset) | info | low | medium | high | critical
    criticality: Mapped[str] = mapped_column(String(10), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CaseGraph(Base):
    """One graph (tab) of a case (ADR 0016). Entities belong to the case; a graph shows a subset of them.

    The first graph of a case is its main graph: it also shows every entity that is in no graph at all, so an
    entity can never get lost. Others are made by "break out" or by hand.
    """
    __tablename__ = "case_graphs"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GraphMember(Base):
    """Entity shown in a graph. Edges are shown when both ends are."""
    __tablename__ = "graph_members"
    graph_id: Mapped[int] = mapped_column(ForeignKey("case_graphs.id", ondelete="CASCADE"), primary_key=True)
    entity_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True, index=True)


class AutoRule(Base):
    """Automation (ADR 0017): when a NEW entity of `entity_type` appears in the case, run `transform` on it."""
    __tablename__ = "auto_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    transform: Mapped[str] = mapped_column(String(200))
    enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Edge(Base):
    __tablename__ = "edges"
    __table_args__ = (UniqueConstraint("case_id", "source_id", "target_id", "type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"))
    target_id: Mapped[int] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(60))
    source: Mapped[str] = mapped_column(String(200), default="manual")
    # analyst's judgement of this link (ADR 0018): "" (not rated) | confirmed | likely | possible | ruled_out
    confidence: Mapped[str] = mapped_column(String(20), default="")
    note: Mapped[str] = mapped_column(Text, default="")  # why: "same photo as the LinkedIn profile"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Job(Base):
    """One background run (today: a transform). Rows are history; live state lives in app.jobs."""
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40), default="transform")
    target: Mapped[str] = mapped_column(String(200))  # e.g. "dns_basic.domain_to_ip"
    params: Mapped[dict] = mapped_column(JSON, default=dict)  # entity_ids, options (never secrets)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JobLog(Base):
    """Append-only output of a job; `seq` orders lines and is the SSE event id used for replay."""
    __tablename__ = "job_logs"
    __table_args__ = (UniqueConstraint("job_id", "seq"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column()
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    stream: Mapped[str] = mapped_column(String(10))  # info | stdout | stderr | result
    text: Mapped[str] = mapped_column(Text)


class User(Base):
    """Local account. Single-user installs have exactly one."""
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(300))  # scrypt$..., see app/auth.py
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class UserSession(Base):
    """Login session. Only the SHA-256 of the cookie token is stored."""
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PluginSetting(Base):
    """Non-secret plugin configuration (secrets live in data/secrets.json, see app/settings.py)."""
    __tablename__ = "plugin_settings"
    __table_args__ = (UniqueConstraint("plugin_id", "key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    plugin_id: Mapped[str] = mapped_column(String(64), index=True)
    key: Mapped[str] = mapped_column(String(64))
    value: Mapped[dict] = mapped_column(JSON)  # {"v": <value>} so any JSON type fits


class Note(Base):
    """Free-text note on a case, optionally about one entity."""
    __tablename__ = "notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id", ondelete="CASCADE"), nullable=True, index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Evidence(Base):
    """A file kept as evidence. Bytes live in data/evidence/case_<id>/<sha256>; this row is the index."""
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id", ondelete="SET NULL"), nullable=True, index=True)
    filename: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    size: Mapped[int] = mapped_column()
    sha256: Mapped[str] = mapped_column(String(64))
    meta: Mapped[dict] = mapped_column(JSON, default=dict)  # web captures: url, final_url, status, captured_at, ...
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class GraphView(Base):
    """A saved look of a case graph: node positions, hidden entity types, zoom/pan."""
    __tablename__ = "graph_views"
    __table_args__ = (UniqueConstraint("case_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Activity(Base):
    """Who did what in a case, append-only (ADR 0018): entity/link changes, runs, captures, intake, reports."""
    __tablename__ = "activity"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    actor: Mapped[str] = mapped_column(String(64), default="")   # username, "automation" or "" (auth disabled)
    action: Mapped[str] = mapped_column(String(40))              # e.g. entity.add, link.rate, capture, report
    detail: Mapped[str] = mapped_column(Text, default="")


class Exploit(Base):
    """An exploitation plan / record for a case (ADR 0019): RECORD & PLAN ONLY, never launched by the app.

    Links a vulnerability/host to candidate exploits (searchsploit, Metasploit module names) and tracks what was
    tried and the result. The analyst runs the actual tool in their own terminal; the app keeps the engagement
    record so it can go in the report (chain of custody for a pentest).
    """
    __tablename__ = "exploits"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("entities.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(300))
    target: Mapped[str] = mapped_column(String(500), default="")        # host / url / ip:port the plan is against
    status: Mapped[str] = mapped_column(String(20), default="planned")  # planned|attempted|succeeded|failed|not_exploitable
    tool: Mapped[str] = mapped_column(String(120), default="")          # e.g. metasploit, sqlmap, manual
    technique: Mapped[str] = mapped_column(String(300), default="")     # e.g. CVE-2021-44228, MITRE ATT&CK T1190
    candidates: Mapped[list] = mapped_column(JSON, default=list)        # [{title, source, ref, url}], e.g. from searchsploit
    outcome: Mapped[str] = mapped_column(Text, default="")             # what happened; point at evidence rows
    operator: Mapped[str] = mapped_column(String(64), default="")       # who is running it
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
