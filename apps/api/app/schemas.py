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


class RunIn(BaseModel):
    transform: str  # "<plugin_id>.<transform_id>"
    entity_ids: list[int]
    options: dict = {}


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
