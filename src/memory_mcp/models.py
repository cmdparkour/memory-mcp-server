from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class MemoryKind(StrEnum):
    preference = "preference"
    project = "project"
    workflow = "workflow"
    knowledge = "knowledge"
    summary = "summary"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Memory(BaseModel):
    model_config = ConfigDict(use_enum_values=False)

    id: str = Field(default_factory=lambda: str(uuid4()))
    kind: MemoryKind
    content: str
    tags: list[str] = Field(default_factory=list)
    source: str = ""
    project: str = ""
    priority: int = Field(default=5, ge=1, le=10)
    created_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)


class SearchResult(BaseModel):
    memory: Memory
    score: float = Field(ge=0.0)
    match_type: str


class MemoryStats(BaseModel):
    total: int
    by_kind: dict[str, int]
    by_project: dict[str, int]
