from pydantic import BaseModel, Field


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
